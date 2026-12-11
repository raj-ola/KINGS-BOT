
import asyncio
import logging
import time

from .binance_streams import BinanceStreamClient
from .market_data import BinanceFuturesClient
from .models import SYMBOLS
from .orderbook import OrderBookManager

log = logging.getLogger("kings.orderbook_controller")

SNAPSHOT_LIMIT = 1000
STALE_AFTER_SECONDS = 5
RESYNC_DELAY_SECONDS = 1
MAX_RESYNC_ATTEMPTS = 5


class OrderBookController:
    """Coordinates Binance depth streams and synchronised local books.

    This controller is observation-only. It cannot place or manage orders.
    """

    def __init__(
        self,
        stream_client=None,
        market_client=None,
        book_manager=None,
        stale_after=STALE_AFTER_SECONDS,
    ):
        self.stream = stream_client or BinanceStreamClient()
        self.market = market_client or BinanceFuturesClient()
        self.books = book_manager or OrderBookManager()

        self.stale_after = stale_after
        self.running = False
        self.consumer_task = None
        self.monitor_task = None
        self.resync_tasks = {}

        self.snapshot_attempts = {
            symbol: 0 for symbol in SYMBOLS
        }
        self.last_snapshot_at = {
            symbol: None for symbol in SYMBOLS
        }
        self.last_error = {
            symbol: None for symbol in SYMBOLS
        }

    async def start(self):
        if self.running:
            return

        self.running = True

        try:
            await self.stream.start()

            self.consumer_task = asyncio.create_task(
                self._consume_events(),
                name="kings-orderbook-consumer",
            )

            self.monitor_task = asyncio.create_task(
                self._monitor_staleness(),
                name="kings-orderbook-stale-monitor",
            )

            for symbol in SYMBOLS:
                self._schedule_resync(symbol)

        except BaseException:
            self.running = False

            tasks = [
                task for task in (
                    self.consumer_task,
                    self.monitor_task,
                    *self.resync_tasks.values(),
                )
                if task is not None
            ]

            for task in tasks:
                task.cancel()

            if tasks:
                await asyncio.gather(
                    *tasks,
                    return_exceptions=True,
                )

            self.consumer_task = None
            self.monitor_task = None
            self.resync_tasks.clear()

            try:
                await self.stream.stop()
            except Exception:
                log.exception("Stream cleanup failed after startup error.")

            raise

        log.info("KINGS order-book controller started.")

    async def _consume_events(self):
        while self.running:
            try:
                event = await asyncio.wait_for(
                    self.stream.get_event(),
                    timeout=1,
                )

                if event.get("provider") != "BINANCE":
                    continue

                if event.get("stream", "").find("@depth") < 0:
                    continue

                symbol = event.get("symbol")

                if symbol not in SYMBOLS:
                    continue

                payload = event.get("payload")

                if not isinstance(payload, dict):
                    continue

                book = self.books.get(symbol)

                if book.state == "SYNCED":
                    accepted = book.apply_event(payload)

                    if not accepted or book.state != "SYNCED":
                        self.last_error[symbol] = (
                            book.invalid_reason or "Depth update rejected."
                        )
                        self._schedule_resync(symbol)

                elif book.state in ("SYNCING", "INVALID"):
                    accepted = book.buffer_event(payload)

                    if not accepted:
                        self.last_error[symbol] = (
                            book.invalid_reason or "Depth buffering failed."
                        )
                        self._schedule_resync(symbol)

            except asyncio.TimeoutError:
                continue

            except asyncio.CancelledError:
                raise

            except Exception:
                log.exception("Order-book event consumer failure.")

    def _schedule_resync(self, symbol):
        if not self.running or symbol not in SYMBOLS:
            return

        current = self.resync_tasks.get(symbol)

        if current is not None and not current.done():
            return

        self.resync_tasks[symbol] = asyncio.create_task(
            self._resynchronise(symbol),
            name=f"kings-orderbook-resync-{symbol}",
        )

    async def _resynchronise(self, symbol):
        book = self.books.get(symbol)

        for attempt in range(1, MAX_RESYNC_ATTEMPTS + 1):
            if not self.running:
                return

            # Reopen buffering after an invalid snapshot while preserving
            # events already buffered during an ongoing sync attempt.
            book.begin_sync()

            self.snapshot_attempts[symbol] += 1

            try:
                # Events continue to arrive and are buffered while
                # the REST snapshot is being retrieved.
                snapshot = await self.market.depth_snapshot(
                    symbol,
                    limit=SNAPSHOT_LIMIT,
                )

                if not self.running:
                    return

                success = book.load_snapshot(snapshot)

                if success and book.state == "SYNCED":
                    self.last_snapshot_at[symbol] = time.time()
                    self.last_error[symbol] = None

                    log.info(
                        "Order book synchronised: %s update_id=%s",
                        symbol,
                        book.last_update_id,
                    )
                    return

                self.last_error[symbol] = (
                    "Snapshot did not bridge buffered depth events."
                )

            except asyncio.CancelledError:
                raise

            except Exception as exc:
                self.last_error[symbol] = (
                    f"{type(exc).__name__}: {exc}"
                )
                log.exception(
                    "Order-book snapshot failed for %s",
                    symbol,
                )

            if attempt < MAX_RESYNC_ATTEMPTS:
                await asyncio.sleep(
                    RESYNC_DELAY_SECONDS * attempt
                )

        # Never expose a book that could not be synchronised.
        book.invalidate(
            self.last_error[symbol] or "Snapshot synchronisation failed."
        )

        log.error(
            "Order book remains unavailable: %s",
            symbol,
        )

    async def _monitor_staleness(self):
        interval = min(1.0, max(0.1, self.stale_after / 2))

        while self.running:
            try:
                for symbol in SYMBOLS:
                    self._check_staleness(symbol)

                await asyncio.sleep(interval)

            except asyncio.CancelledError:
                raise

            except Exception:
                log.exception("Order-book stale monitor failure.")
                await asyncio.sleep(interval)

    def _check_staleness(self, symbol):
        book = self.books.get(symbol)

        if book.state != "SYNCED":
            return False

        if book.last_update_time is None:
            return False

        age = time.monotonic() - book.last_update_time

        if age > self.stale_after:
            book.invalidate(
                f"Depth feed stale for {age:.2f} seconds."
            )
            self.last_error[symbol] = book.invalid_reason
            self._schedule_resync(symbol)
            return False

        return True

    def get_book(self, symbol):
        """Return a book only if it is synchronised and fresh."""

        if symbol not in SYMBOLS:
            raise ValueError(
                f"Symbol not permitted by KINGS: {symbol}"
            )

        if not self.running:
            return None

        if not self._check_staleness(symbol):
            return None

        book = self.books.get(symbol)

        return book.snapshot()

    def get_depth(self, symbol, percent=0.5):
        """Return aggregated depth only from a fresh synchronised book."""

        if symbol not in SYMBOLS:
            raise ValueError(
                f"Symbol not permitted by KINGS: {symbol}"
            )

        if not self.running or not self._check_staleness(symbol):
            return None

        return self.books.get(symbol).depth(percent=percent)

    def health(self):
        result = {
            "running": self.running,
            "symbols": {},
        }

        for symbol in SYMBOLS:
            book = self.books.get(symbol)
            fresh = self._check_staleness(symbol)

            result["symbols"][symbol] = {
                "state": book.state,
                "fresh": fresh,
                "snapshot_attempts": self.snapshot_attempts[symbol],
                "last_snapshot_at": self.last_snapshot_at[symbol],
                "last_error": self.last_error[symbol],
                "book": book.snapshot(),
            }

        result["websocket"] = self.stream.health()
        return result

    async def stop(self):
        self.running = False

        if self.consumer_task is not None:
            self.consumer_task.cancel()

            await asyncio.gather(
                self.consumer_task,
                return_exceptions=True,
            )

            self.consumer_task = None

        tasks = list(self.resync_tasks.values())

        for task in tasks:
            task.cancel()

        if tasks:
            await asyncio.gather(
                *tasks,
                return_exceptions=True,
            )

        self.resync_tasks.clear()

        if self.monitor_task is not None:
            self.monitor_task.cancel()
            await asyncio.gather(
                self.monitor_task,
                return_exceptions=True,
            )
            self.monitor_task = None

        await self.stream.stop()
        await self.market.close()

        for symbol in SYMBOLS:
            self.books.get(symbol).invalidate(
                "Order-book controller stopped."
            )

        log.info("KINGS order-book controller stopped.")
