
import math
import time
from collections import deque

from .models import SYMBOLS


class LocalOrderBook:
    """Sequence-validated Bybit V5 linear local order book."""

    def __init__(self, symbol, max_buffer=20000):
        if symbol not in SYMBOLS:
            raise ValueError(f"Symbol not permitted by KINGS: {symbol}")

        self.symbol = symbol
        self.max_buffer = max_buffer
        self.buffer = deque(maxlen=max_buffer)

        self.bids = {}
        self.asks = {}

        self.last_update_id = None
        self.state = "SYNCING"
        self.last_update_time = None
        self.invalid_reason = None

    @staticmethod
    def _number(value, field):
        try:
            number = float(value)
        except (TypeError, ValueError):
            raise ValueError(f"Invalid {field} value.")

        if not math.isfinite(number):
            raise ValueError(f"Non-finite {field} value.")

        return number

    @staticmethod
    def _levels(rows, side):
        result = {}

        for row in rows:
            if not isinstance(row, (list, tuple)) or len(row) < 2:
                raise ValueError(f"Invalid {side} snapshot level.")

            price = LocalOrderBook._number(row[0], "price")
            quantity = LocalOrderBook._number(row[1], "quantity")

            if price <= 0 or quantity < 0:
                raise ValueError(f"Invalid {side} snapshot values.")

            if quantity > 0:
                result[price] = quantity

        return result

    def begin_sync(self):
        """Prepare a fresh snapshot synchronisation and allow event buffering."""
        if self.state != "SYNCING":
            self.buffer.clear()

        self.bids.clear()
        self.asks.clear()
        self.last_update_id = None
        self.last_update_time = None
        self.invalid_reason = None
        self.state = "SYNCING"

    def load_stream_snapshot(self, event):
        """Load an authoritative provider snapshot without merging stale levels."""
        if not isinstance(event, dict) or event.get("s") != self.symbol:
            raise ValueError("Provider snapshot symbol mismatch.")

        update_id = event.get("u")
        if not isinstance(update_id, int) or isinstance(update_id, bool) or update_id < 0:
            raise ValueError("Invalid provider snapshot update ID.")

        bids = self._levels(event.get("b"), "bid")
        asks = self._levels(event.get("a"), "ask")

        self.bids = bids
        self.asks = asks
        self.last_update_id = update_id
        self.buffer.clear()
        self.invalid_reason = None

        try:
            self._validate_uncrossed()
        except ValueError as exc:
            self.invalidate(f"Provider snapshot rejected: {exc}")
            return False

        self.last_update_time = time.monotonic()
        self.state = "SYNCED"
        return True

    def buffer_event(self, event):
        if self.state == "INVALID":
            return False

        if not isinstance(event, dict):
            raise ValueError("Depth event must be an object.")

        if event.get("s") != self.symbol:
            return False

        if not all(key in event for key in ("U", "u", "pu", "b", "a")):
            raise ValueError("Depth event is missing sequence or level fields.")

        first = event["U"]
        final = event["u"]
        previous = event["pu"]

        if not all(isinstance(value, int) for value in (first, final, previous)):
            raise ValueError("Depth update IDs must be integers.")

        if first > final or previous < 0:
            raise ValueError("Invalid depth update sequence.")

        if len(self.buffer) >= self.max_buffer:
            self.invalidate("Depth event buffer capacity exceeded.")
            return False

        self.buffer.append(event)
        return True

    def load_snapshot(self, snapshot):
        """Load a REST snapshot and synchronise buffered stream events."""

        if not isinstance(snapshot, dict):
            raise ValueError("Snapshot must be an object.")

        update_id = snapshot.get("lastUpdateId")

        if not isinstance(update_id, int) or update_id < 0:
            raise ValueError("Invalid snapshot lastUpdateId.")

        bids = self._levels(snapshot.get("bids"), "bid")
        asks = self._levels(snapshot.get("asks"), "ask")

        self.bids = bids
        self.asks = asks
        self.last_update_id = update_id
        self.state = "SYNCING"
        self.invalid_reason = None
        self.last_update_time = None

        buffered = list(self.buffer)
        self.buffer.clear()

        # USD-M Futures permits the first event to cover lastUpdateId inclusively.
        bridge_id = update_id

        buffered = [
            event for event in buffered
            if event["u"] >= bridge_id
        ]

        first_index = None

        for index, event in enumerate(buffered):
            covers_snapshot = event["U"] <= bridge_id <= event["u"]

            if covers_snapshot:
                first_index = index
                break

        if first_index is None:
            # Keep future events for a later snapshot or bridging update.
            for event in buffered:
                if event["u"] > update_id:
                    self.buffer.append(event)
            return False

        first_event = buffered[first_index]

        try:
            self._apply_levels(first_event)
            self.last_update_id = first_event["u"]
            self._validate_uncrossed()
        except ValueError as exc:
            self.invalidate(f"Snapshot bridge rejected: {exc}")
            return False

        self.last_update_time = time.monotonic()
        self.state = "SYNCED"

        for event in buffered[first_index + 1:]:
            if not self.apply_event(event):
                return False

        return self.state == "SYNCED"

    def _validate_uncrossed(self):
        bid = self.best_bid()
        ask = self.best_ask()

        if bid is not None and ask is not None and bid >= ask:
            raise ValueError(
                f"Crossed or locked book: best bid {bid}, best ask {ask}."
            )

    def _apply_levels(self, event):
        if event.get("bybit_type") == "snapshot":
            self.bids.clear()
            self.asks.clear()

        for side_name, levels in (("b", self.bids), ("a", self.asks)):
            updates = event.get(side_name)

            if not isinstance(updates, list):
                raise ValueError("Invalid depth update levels.")

            for row in updates:
                if not isinstance(row, (list, tuple)) or len(row) < 2:
                    raise ValueError("Invalid depth update level.")

                price = self._number(row[0], "price")
                quantity = self._number(row[1], "quantity")

                if price <= 0 or quantity < 0:
                    raise ValueError("Invalid depth update values.")

                if quantity == 0:
                    levels.pop(price, None)
                else:
                    levels[price] = quantity

    def apply_event(self, event):
        """Apply a new event only when its previous ID is continuous."""

        if self.state != "SYNCED":
            self.buffer_event(event)
            return False

        if event.get("s") != self.symbol:
            return False

        first = event.get("U")
        final = event.get("u")
        previous = event.get("pu")

        if (
            not all(isinstance(value, int) and not isinstance(value, bool)
                    for value in (first, final, previous))
            or first < 0
            or final < first
            or previous < 0
        ):
            self.invalidate("Invalid depth sequence fields.")
            return False

        if final <= self.last_update_id:
            return True

        if previous != self.last_update_id:
            self.invalidate(
                f"Sequence gap: expected pu={self.last_update_id}, "
                f"received pu={previous}."
            )
            return False

        try:
            self._apply_levels(event)
            self._validate_uncrossed()
        except ValueError as exc:
            self.invalidate(str(exc))
            return False

        self.last_update_id = final
        self.last_update_time = time.monotonic()
        return True

    def invalidate(self, reason):
        self.state = "INVALID"
        self.invalid_reason = reason
        self.last_update_time = None
        self.bids.clear()
        self.asks.clear()
        self.last_update_id = None
        self.buffer.clear()

    def best_bid(self):
        return max(self.bids) if self.bids else None

    def best_ask(self):
        return min(self.asks) if self.asks else None

    def spread(self):
        bid = self.best_bid()
        ask = self.best_ask()

        if bid is None or ask is None:
            return None

        return ask - bid

    def spread_bps(self):
        bid = self.best_bid()
        ask = self.best_ask()

        if bid is None or ask is None:
            return None

        midpoint = (bid + ask) / 2
        if midpoint <= 0:
            return None

        return (ask - bid) / midpoint * 10000

    def depth(self, percent=0.5):
        """Aggregate liquidity within percent of the mid price."""

        if self.state != "SYNCED":
            raise RuntimeError("Order book is not synchronised.")

        if not math.isfinite(percent) or percent <= 0:
            raise ValueError("Depth percentage must be positive.")

        bid = self.best_bid()
        ask = self.best_ask()

        if bid is None or ask is None:
            raise RuntimeError("Order book has no usable top levels.")

        midpoint = (bid + ask) / 2
        lower = midpoint * (1 - percent / 100)
        upper = midpoint * (1 + percent / 100)

        bid_quantity = sum(
            quantity for price, quantity in self.bids.items()
            if lower <= price <= midpoint
        )

        ask_quantity = sum(
            quantity for price, quantity in self.asks.items()
            if midpoint <= price <= upper
        )

        return {
            "bid_quantity": bid_quantity,
            "ask_quantity": ask_quantity,
            "bid_levels": sum(
                1 for price in self.bids if lower <= price <= midpoint
            ),
            "ask_levels": sum(
                1 for price in self.asks if midpoint <= price <= upper
            ),
        }

    def snapshot(self):
        if self.state != "SYNCED":
            return {
                "symbol": self.symbol,
                "state": self.state,
                "last_update_id": self.last_update_id,
                "invalid_reason": self.invalid_reason,
            }

        bid = self.best_bid()
        ask = self.best_ask()

        return {
            "symbol": self.symbol,
            "state": self.state,
            "last_update_id": self.last_update_id,
            "best_bid": bid,
            "best_ask": ask,
            "spread": self.spread(),
            "spread_bps": self.spread_bps(),
            "bid_levels": len(self.bids),
            "ask_levels": len(self.asks),
            "last_update_age_seconds": (
                time.monotonic() - self.last_update_time
                if self.last_update_time is not None else None
            ),
        }


class OrderBookManager:
    """Maintains independent local books for KINGS-approved symbols."""

    def __init__(self):
        self.books = {
            symbol: LocalOrderBook(symbol)
            for symbol in SYMBOLS
        }

    def get(self, symbol):
        if symbol not in self.books:
            raise ValueError(f"Symbol not permitted by KINGS: {symbol}")
        return self.books[symbol]

    def health(self):
        return {
            symbol: book.snapshot()
            for symbol, book in self.books.items()
        }

    def invalidate_all(self, reason):
        for book in self.books.values():
            book.invalidate(reason)
