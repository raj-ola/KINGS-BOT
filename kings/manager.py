import asyncio
import json
import logging

from .models import SYMBOLS, utc_now
from .market_data import BinanceFuturesClient
from .strategy import analyze
from .storage import Store
from .notifications import notify
from .orderbook_controller import OrderBookController
from .liquidity import assess_liquidity

log = logging.getLogger("kings")


def fmt_candidate(candidate, liquidity=None):
    message = (
        f"KINGS SIGNAL - {candidate.symbol} {candidate.side}\n"
        f"Method: {candidate.method} | Grade: {candidate.grade}\n"
        f"Entry zone: {candidate.entry_low} - {candidate.entry_high}\n"
        f"Structural stop: {candidate.stop}\n"
        f"TP1 / TP2 / TP3: {' / '.join(map(str, candidate.targets))}\n"
        f"Gross R to TP1: {candidate.rr_to_tp1}R\n"
        f"Reason: {candidate.rationale}\n"
        f"Status: {candidate.status}\n"
        "Manual execution only; no order was placed."
    )

    if liquidity is not None:
        message += (
            f"\nVisible liquidity: {liquidity.get('status', 'UNAVAILABLE')}"
            f" | Imbalance: {liquidity.get('imbalance')}"
            f" | Spread (bps): {liquidity.get('spread_bps')}"
            f"\nLiquidity note: {liquidity.get('reason')}"
        )

    return message


class KingsManager:
    def __init__(self):
        self.client = BinanceFuturesClient()
        self.store = Store()
        self.last_scan = None
        self._last_review_fingerprint = {}
        self.orderbook = OrderBookController()
        self.orderbook_started = False
        self.orderbook_start_error = None

    async def start(self):
        if self.orderbook_started:
            return True
        try:
            await self.orderbook.start()
            self.orderbook_started = True
            self.orderbook_start_error = None
            return True
        except Exception as exc:
            self.orderbook_started = False
            self.orderbook_start_error = f"{type(exc).__name__}: {exc}"
            log.exception("Order-book startup failed; technical scanning remains available.")
            return False

    def orderbook_health(self):
        try:
            result = self.orderbook.health()
        except Exception as exc:
            result = {"running": False, "error": f"{type(exc).__name__}: {exc}"}
        if self.orderbook_start_error:
            result["startup_error"] = self.orderbook_start_error
        return result

    async def scan(self):
        started = utc_now()
        summary = {
            "symbols": {},
            "new_signals": 0,
            "errors": [],
        }

        try:
            for symbol in SYMBOLS:
                try:
                    candles, price = await asyncio.gather(
                        self.client.candles_4h(symbol),
                        self.client.ticker(symbol),
                    )

                    candidates, context = analyze(symbol, candles, price)

                    book = None
                    depth = None
                    try:
                        book = self.orderbook.get_book(symbol)
                        depth = self.orderbook.get_depth(symbol, percent=0.5)
                    except Exception:
                        log.exception("Liquidity retrieval failed for %s", symbol)

                    liquidity_assessments = []
                    for candidate in candidates:
                        try:
                            liquidity = assess_liquidity(candidate, book, depth)
                        except Exception as exc:
                            log.exception(
                                "Liquidity assessment failed for %s; "
                                "preserving technical signal.",
                                candidate.symbol,
                            )
                            liquidity = {
                                "status": "UNAVAILABLE",
                                "imbalance": None,
                                "spread_bps": None,
                                "reason": (
                                    "Liquidity assessment failed: "
                                    f"{type(exc).__name__}."
                                ),
                            }

                        liquidity_assessments.append(liquidity)

                    summary["symbols"][symbol] = {
                        "price": price,
                        "context": context,
                        "candidates": [
                            candidate.to_dict()
                            for candidate in candidates
                        ],
                        "liquidity": {
                            "book": book,
                            "depth": depth,
                            "assessments": liquidity_assessments,
                        },
                    }

                    for candidate, liquidity in zip(candidates, liquidity_assessments):
                        if self.store.add_signal(candidate):
                            summary["new_signals"] += 1
                            await notify(fmt_candidate(candidate, liquidity))

                except Exception as exc:
                    log.exception("Scan failed for %s", symbol)
                    summary["errors"].append(
                        f"{symbol}: {type(exc).__name__}: {exc}"
                    )

            await self._manage_open_trades()

            status = "PARTIAL" if summary["errors"] else "OK"
            self.store.record_run(status, summary, started)
            self.last_scan = utc_now()

            return {
                "status": status,
                "started_at": started,
                "finished_at": self.last_scan,
                **summary,
            }

        except Exception:
            self.store.record_run("FAILED", summary, started)
            raise

    @staticmethod
    def _event_summary(events):
        lines = []

        for event in events:
            event_type = event["event_type"]
            price = event.get("price")
            quantity = event.get("quantity")

            if event_type == "USER_CONFIRMED_FILL":
                lines.append("Initial fill: user-confirmed")

            elif event_type == "PARTIAL_EXIT_CONFIRMED":
                details = []
                if quantity is not None:
                    details.append(f"quantity {quantity}")
                if price is not None:
                    details.append(f"price {price}")

                lines.append(
                    "Partial exit confirmed: "
                    + (", ".join(details) if details else "details unavailable")
                )

            elif event_type in ("STOP_CONFIRMED", "FULL_TP_CONFIRMED", "CLOSED"):
                details = []
                if price is not None:
                    details.append(f"price {price}")
                if quantity is not None:
                    details.append(f"quantity {quantity}")

                lines.append(
                    f"{event_type}: "
                    + (", ".join(details) if details else "user-confirmed")
                )

        return lines

    async def _manage_open_trades(self):
        for trade in self.store.trades(open_only=True):
            try:
                trade_id = trade["id"]
                symbol = trade["symbol"]
                side = trade["side"]

                price = await self.client.ticker(symbol)

                entry = float(trade["entry_price"])
                stop = float(trade["stop_price"])
                original_quantity = trade.get("quantity")
                remaining_quantity = trade.get("remaining_quantity")

                if remaining_quantity is not None:
                    remaining_quantity = float(remaining_quantity)

                old_best = trade.get("best_favourable")
                old_best = float(old_best) if old_best is not None else entry

                if side == "LONG":
                    best = max(old_best, price)
                    favourable = best - entry
                    current_favourable = price - entry
                    stop_touched = price <= stop
                elif side == "SHORT":
                    best = min(old_best, price)
                    favourable = entry - best
                    current_favourable = entry - price
                    stop_touched = price >= stop
                else:
                    log.error(
                        "Trade %s has unsupported side %s",
                        trade_id,
                        side,
                    )
                    continue

                self.store.update_best(trade_id, best)

                giveback = max(0.0, favourable - current_favourable)

                surrendered = (
                    giveback / favourable * 100
                    if favourable > 0
                    else None
                )

                targets = json.loads(trade["targets"])
                touched = []

                for index, target in enumerate(targets[:3], 1):
                    crossed = (
                        price >= target
                        if side == "LONG"
                        else price <= target
                    )
                    if crossed:
                        touched.append(f"TP{index}")

                events = self.store.trade_events(trade_id)
                confirmed_events = self._event_summary(events)

                if stop_touched:
                    action = "EXIT REVIEW - STOP PRICE CROSSED"
                elif surrendered is not None and surrendered >= 75:
                    action = "URGENT PROFIT-PROTECTION REVIEW"
                elif surrendered is not None and surrendered >= 50:
                    action = "PROTECT PROFITS REVIEW"
                elif surrendered is not None and surrendered >= 25:
                    action = "MONITOR GIVEBACK"
                else:
                    action = "HOLD / REVIEW STRUCTURE"

                if remaining_quantity is None:
                    remaining_text = "unknown"
                else:
                    remaining_text = f"{remaining_quantity:.8g}"

                if original_quantity is None:
                    original_text = "unknown"
                else:
                    original_text = f"{float(original_quantity):.8g}"

                if surrendered is None:
                    surrendered_text = "unknown"
                    giveback_band = "unknown"
                else:
                    surrendered_text = f"{surrendered:.1f}%"
                    giveback_band = int(surrendered // 10) * 10

                observed_text = (
                    ", ".join(touched) if touched else "none"
                )

                confirmed_text = (
                    "\n".join(confirmed_events)
                    if confirmed_events
                    else "No confirmed exit events recorded."
                )

                message = (
                    f"KINGS POSITION REVIEW - {symbol} {side}\n"
                    f"Trade ID: {trade_id}\n"
                    f"Entry: {entry} | Current price: {price}\n"
                    f"Original quantity: {original_text}\n"
                    f"Remaining quantity: {remaining_text}\n"
                    f"Best favourable price: {best}\n"
                    f"Maximum favourable excursion: {favourable:.8g}\n"
                    f"Current favourable movement: {current_favourable:.8g}\n"
                    f"Giveback: {giveback:.8g}\n"
                    f"MFE surrendered: {surrendered_text}\n"
                    f"Observed target crossings: {observed_text}\n"
                    f"Stop price crossed by ticker: {stop_touched}\n"
                    f"Confirmed trade events:\n{confirmed_text}\n"
                    f"Decision: {action}\n"
                    "A target or stop crossing is only a price observation. "
                    "It does not confirm an exchange fill or closure. "
                    "All trade actions require user confirmation."
                )

                fingerprint = (
                    action,
                    tuple(touched),
                    stop_touched,
                    remaining_quantity,
                    tuple(confirmed_events),
                    giveback_band,
                )

                if self._last_review_fingerprint.get(trade_id) == fingerprint:
                    continue

                sent = await notify(message)

                if sent:
                    self._last_review_fingerprint[trade_id] = fingerprint

            except Exception:
                log.exception(
                    "Could not manage trade id=%s",
                    trade.get("id"),
                )

    async def close(self):
        try:
            await self.orderbook.stop()
        except Exception:
            log.exception("Order-book controller shutdown failed.")
        finally:
            self.orderbook_started = False
            try:
                await self.client.close()
            finally:
                self.store.close()
