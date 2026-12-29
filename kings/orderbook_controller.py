
import asyncio
import logging
import time

from .blofin_streams import BlofinStreamClient
from .market_data import BlofinFuturesClient
from .models import SYMBOLS
from .orderbook import OrderBookManager

log = logging.getLogger("kings.orderbook_controller")

SNAPSHOT_LIMIT = 100
STALE_AFTER_SECONDS = 5
RESYNC_DELAY_SECONDS = 1
MAX_RESYNC_ATTEMPTS = 5
SNAPSHOT_BRIDGE_WAIT_SECONDS = 2.0
SNAPSHOT_BRIDGE_POLL_SECONDS = 0.01
RESYNC_RETRY_DELAY_SECONDS = 5
STARTUP_SYNC_TIMEOUT_SECONDS = 15
STARTUP_SYNC_POLL_SECONDS = 0.1


class OrderBookController:
    """Coordinates BloFin depth streams and synchronised local books.

    This controller is observation-only. It cannot place or manage orders.
    """

    def __init__(
        self,
        stream_client=None,
        market_client=None,
        book_manager=None,
        stale_after=STALE_AFTER_SECONDS,
        startup_sync_timeout=STARTUP_SYNC_TIMEOUT_SECONDS,
        on_market_event=None,
    ):
        self.stream = stream_client or BlofinStreamClient()
        self.market = market_client or BlofinFuturesClient()
        self.books = book_manager or OrderBookManager()
        self.on_market_event = on_market_event

        self.stale_after = stale_after
        self.startup_sync_timeout = max(0.0, float(startup_sync_timeout))
        self.startup_sync_complete = False
        self.startup_sync_timed_out = False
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
        self.startup_sync_complete = False
        self.startup_sync_timed_out = False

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

            if getattr(self.market, "supports_sequenced_snapshots", True):
                for symbol in SYMBOLS:
                    self._schedule_resync(symbol)

            await self._wait_for_initial_sync()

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

    async def _wait_for_initial_sync(self):
        """Wait briefly for both books, without blocking startup indefinitely."""
        deadline = time.monotonic() + self.startup_sync_timeout
        pending = list(SYMBOLS)

        while self.running:
            pending = [
                symbol
                for symbol in SYMBOLS
                if not self._check_staleness(symbol)
            ]

            if not pending:
                self.startup_sync_complete = True
                log.info("Initial order books are synchronised and fresh.")
                return

            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break

            await asyncio.sleep(
                min(STARTUP_SYNC_POLL_SECONDS, remaining)
            )

        self.startup_sync_timed_out = bool(pending)

        if pending:
            log.warning(
                "Initial order-book synchronisation timed out after "
                "%.1f seconds. Continuing technical scans without live "
                "liquidity for: %s",
                self.startup_sync_timeout,
                ", ".join(pending),
            )

    async def _consume_events(self):
        while self.running:
            try:
                event = await asyncio.wait_for(
                    self.stream.get_event(),
                    timeout=1,
                )

                if event.get("provider") != "BLOFIN":
                    continue

                if not event.get("stream", "").startswith("books."):
                    callback = self.on_market_event
                    if callback is not None:
                        try:
                            result = callback(event)
                            if asyncio.iscoroutine(result):
                                await result
                        except Exception:
                            log.exception("Market-event observer failed; order-book processing continues.")
                    continue

                symbol = event.get("symbol")

                if symbol not in SYMBOLS:
                    continue

                payload = event.get("payload")

                if not isinstance(payload, dict):
                    continue

                book = self.books.get(symbol)

                if payload.get("blofin_type") == "snapshot":
                    try:
                        accepted = book.load_stream_snapshot(payload)
                    except Exception as exc:
                        accepted = False
                        self.last_error[symbol] = (
                            f"{type(exc).__name__}: {exc}"
                        )

                    if accepted:
                        self.last_snapshot_at[symbol] = time.time()
                        self.last_error[symbol] = None
                    else:
                        self.last_error[symbol] = (
                            self.last_error[symbol]
                            or book.invalid_reason
                            or "Provider snapshot rejected."
                        )
                        self._schedule_resync(symbol)
                    continue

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

    async def _wait_for_snapshot_bridge(self, symbol, snapshot):
        """Wait for a buffered event covering this exact REST snapshot."""
        if not isinstance(snapshot, dict):
            return True

        update_id = snapshot.get("lastUpdateId")
        if (
            not isinstance(update_id, int)
            or isinstance(update_id, bool)
        ):
            # load_snapshot remains responsible for authoritative validation.
            return True

        deadline = time.monotonic() + SNAPSHOT_BRIDGE_WAIT_SECONDS
        book = self.books.get(symbol)

        while self.running:
            buffered = list(book.buffer)

            first_reaching = next(
                (
                    event for event in buffered
                    if event["u"] >= update_id
                ),
                None,
            )

            if first_reaching is not None:
                # Once the stream has passed the snapshot ID without
                # overlapping it, this snapshot cannot be used safely.
                return first_reaching["U"] <= update_id

            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return False

            await asyncio.sleep(
                min(SNAPSHOT_BRIDGE_POLL_SECONDS, remaining)
            )

        return False

    async def _resynchronise(self, symbol):
        book = self.books.get(symbol)

        if not getattr(self.market, "supports_sequenced_snapshots", True):
            # BloFin REST books have no sequence ID. A REST snapshot cannot be
            # safely bridged into the WebSocket delta stream, so resync by
            # reconnecting the public feed and waiting for its authoritative
            # 200-level snapshot instead.
            while self.running:
                self.snapshot_attempts[symbol] += 1
                try:
                    resync = getattr(self.stream, "resync", None)
                    if not callable(resync):
                        raise RuntimeError("BloFin stream does not support resync.")

                    await resync(symbol)
                    deadline = time.monotonic() + STARTUP_SYNC_TIMEOUT_SECONDS
                    while self.running and time.monotonic() < deadline:
                        if book.state == "SYNCED":
                            self.last_snapshot_at[symbol] = time.time()
                            self.last_error[symbol] = None
                            return
                        await asyncio.sleep(STARTUP_SYNC_POLL_SECONDS)

                    self.last_error[symbol] = (
                        "BloFin WebSocket snapshot did not arrive before the "
                        "resynchronisation timeout."
                    )
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    self.last_error[symbol] = f"{type(exc).__name__}: {exc}"
                    log.debug(
                        "BloFin order-book resync failed for %s: %s",
                        symbol,
                        exc,
                    )

                if self.running:
                    await asyncio.sleep(RESYNC_RETRY_DELAY_SECONDS)
            return

        # Keep retrying while the controller is running. A failed cycle must
        # not depend on another incoming depth event to trigger recovery.
        while self.running:
            for attempt in range(1, MAX_RESYNC_ATTEMPTS + 1):
                if not self.running:
                    return

                # Reopen buffering after an invalid snapshot while preserving
                # events already buffered during an ongoing sync attempt.
                book.begin_sync()
                self.snapshot_attempts[symbol] += 1

                try:
                    # Depth events continue to arrive and buffer during REST.
                    snapshot = await self.market.depth_snapshot(
                        symbol,
                        limit=SNAPSHOT_LIMIT,
                    )

                    if not self.running:
                        return

                    # A BloFin WebSocket snapshot is authoritative and may
                    # arrive while the REST fallback is in flight. Preserve
                    # that newer synchronized state instead of replacing it
                    # with an older REST snapshot.
                    if book.state == "SYNCED" and book.last_update_id is not None:
                        self.last_snapshot_at[symbol] = time.time()
                        self.last_error[symbol] = None
                        return

                    bridge_ready = await self._wait_for_snapshot_bridge(
                        symbol,
                        snapshot,
                    )

                    if not self.running:
                        return

                    if not bridge_ready:
                        update_id = snapshot.get("lastUpdateId")
                        buffered = list(book.buffer)

                        first_reaching = next(
                            (
                                event for event in buffered
                                if event["u"] >= update_id
                            ),
                            None,
                        )

                        if first_reaching is None:
                            reason = (
                                "No buffered depth event covered snapshot "
                                f"lastUpdateId={update_id} within "
                                f"{SNAPSHOT_BRIDGE_WAIT_SECONDS:.2f}s."
                            )
                        else:
                            reason = (
                                "Snapshot was overtaken before a bridging "
                                f"event arrived: snapshot={update_id}, "
                                f"first_event_U={first_reaching['U']}, "
                                f"first_event_u={first_reaching['u']}."
                            )

                        self.last_error[symbol] = reason
                        log.debug(
                            "Snapshot bridge not ready for %s: %s",
                            symbol,
                            reason,
                        )

                    else:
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
                            book.invalid_reason
                            or "Snapshot bridge or subsequent sequence validation failed."
                        )

                except asyncio.CancelledError:
                    raise

                except Exception as exc:
                    self.last_error[symbol] = (
                        f"{type(exc).__name__}: {exc}"
                    )
                    # Individual transient failures are kept out of the
                    # error log. The exhausted retry cycle is logged below.
                    log.debug(
                        "Order-book snapshot attempt %s/%s failed for %s: %s",
                        attempt,
                        MAX_RESYNC_ATTEMPTS,
                        symbol,
                        exc,
                    )

                if attempt < MAX_RESYNC_ATTEMPTS:
                    await asyncio.sleep(
                        RESYNC_DELAY_SECONDS * attempt
                    )

            if not self.running:
                return

            # Never expose a book that could not be synchronised.
            reason = (
                self.last_error[symbol]
                or "Snapshot synchronisation failed."
            )
            book.invalidate(reason)

            log.warning(
                "Order book remains unavailable: %s. "
                "Retrying a fresh snapshot cycle in %.1f seconds. "
                "Reason: %s",
                symbol,
                RESYNC_RETRY_DELAY_SECONDS,
                reason,
            )

            await asyncio.sleep(RESYNC_RETRY_DELAY_SECONDS)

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
            "startup_sync_complete": self.startup_sync_complete,
            "startup_sync_timed_out": self.startup_sync_timed_out,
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
