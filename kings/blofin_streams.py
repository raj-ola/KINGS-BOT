import asyncio
import json
import logging
import time
from datetime import datetime, timezone

from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed

from .config import settings
from .market_data import INSTRUMENTS
from .models import SYMBOLS

log = logging.getLogger("kings.blofin_streams")

BASE_URL = settings.blofin_ws_url.rstrip("/")
DEPTH_CHANNEL = "books"
DEPTH_LEVEL = 200

RECONNECT_MIN_SECONDS = 1
RECONNECT_MAX_SECONDS = 60
MAX_CONNECTION_AGE_SECONDS = 23 * 60 * 60 + 50 * 60
QUEUE_MAX_SIZE = 10000

SYMBOL_BY_INSTRUMENT = {instrument: symbol for symbol, instrument in INSTRUMENTS.items()}


class BlofinStreamClient:
    """Public BloFin futures market stream collector.

    This component only receives market data. It cannot place, amend, or
    cancel exchange orders. BloFin's `books` channel supplies the authoritative
    200-level snapshot and sequence-aware incremental updates.
    """

    def __init__(self):
        self.symbols = tuple(SYMBOLS)
        self.queue = asyncio.Queue(maxsize=QUEUE_MAX_SIZE)
        self.tasks = []
        self.running = False
        self.started_at = None
        self.last_received = {}
        self.connection_state = {
            "public": "STOPPED",
            "market": "STOPPED",
        }
        self.reconnect_counts = {
            "public": 0,
            "market": 0,
        }
        self.orderbook_update_ids = {}
        self.dropped_events = 0
        self._resync_lock = asyncio.Lock()

    def _topics(self, route):
        if route == "public":
            return [
                {"channel": DEPTH_CHANNEL, "instId": INSTRUMENTS[symbol]}
                for symbol in self.symbols
            ]
        if route == "market":
            return [
                {"channel": "tickers", "instId": INSTRUMENTS[symbol]}
                for symbol in self.symbols
            ]
        raise ValueError(f"Unsupported BloFin route: {route}")

    def _url(self, route):
        self._topics(route)
        return BASE_URL

    async def start(self):
        if self.running:
            return

        self.running = True
        self.started_at = time.monotonic()

        try:
            self.tasks.append(
                asyncio.create_task(
                    self._connection_loop("public"),
                    name="kings-blofin-public",
                )
            )
            self.tasks.append(
                asyncio.create_task(
                    self._connection_loop("market"),
                    name="kings-blofin-market",
                )
            )

        except BaseException:
            self.running = False

            for task in self.tasks:
                task.cancel()

            if self.tasks:
                await asyncio.gather(
                    *self.tasks,
                    return_exceptions=True,
                )

            self.tasks.clear()

            for route in self.connection_state:
                self.connection_state[route] = "STOPPED"

            raise

        log.info(
            "BloFin streams starting for symbols: %s",
            ", ".join(self.symbols),
        )

    @staticmethod
    def _integer(value, field):
        try:
            parsed = int(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Invalid BloFin {field}.") from exc
        if parsed < 0:
            raise ValueError(f"Invalid BloFin {field}.")
        return parsed

    @classmethod
    def _symbol(cls, instrument):
        return SYMBOL_BY_INSTRUMENT.get(instrument)

    def _orderbook_event(self, route, topic, message):
        arg = message.get("arg")
        data = message.get("data")
        if not isinstance(arg, dict) or not isinstance(data, dict):
            return None
        if arg.get("channel") != DEPTH_CHANNEL:
            return None

        symbol = self._symbol(arg.get("instId"))
        if symbol not in SYMBOLS:
            return None

        try:
            update_id = self._integer(data.get("seqId"), "order-book sequence ID")
            previous_id = self._integer(data.get("prevSeqId"), "order-book previous sequence ID")
        except ValueError:
            return None

        message_type = message.get("action")
        if message_type == "snapshot":
            first_id = 0
            previous_id = 0
        elif message_type == "update":
            prior = self.orderbook_update_ids.get(symbol)
            if prior is None or update_id <= prior:
                return None
            first_id = previous_id
        else:
            return None

        bids = data.get("bids")
        asks = data.get("asks")
        if not isinstance(bids, list) or not isinstance(asks, list):
            return None

        timestamp = data.get("ts")
        try:
            timestamp = int(timestamp)
        except (TypeError, ValueError):
            timestamp = int(time.time() * 1000)

        payload = {
            "e": "depthUpdate",
            "s": symbol,
            "U": first_id,
            "u": update_id,
            "pu": previous_id,
            "b": bids,
            "a": asks,
            "E": timestamp,
            "T": timestamp,
            "blofin_type": message_type,
        }
        self.orderbook_update_ids[symbol] = update_id
        return {
            "provider": "BLOFIN",
            "route": route,
            "stream": topic,
            "symbol": symbol,
            "event_type": "depthUpdate",
            "received_at": datetime.now(timezone.utc).isoformat(),
            "payload": payload,
        }

    @classmethod
    def _ticker_event(cls, route, topic, message):
        arg = message.get("arg")
        rows = message.get("data")
        if not isinstance(arg, dict) or not isinstance(rows, list) or not rows:
            return None
        if arg.get("channel") != "tickers" or not isinstance(rows[0], dict):
            return None

        data = rows[0]
        symbol = cls._symbol(data.get("instId") or arg.get("instId"))
        if symbol not in SYMBOLS:
            return None

        last_price = data.get("last")
        if last_price in (None, ""):
            return None

        timestamp = data.get("ts")
        try:
            timestamp = int(timestamp)
        except (TypeError, ValueError):
            timestamp = int(time.time() * 1000)

        payload = {
            "e": "priceUpdate",
            "s": symbol,
            "p": last_price,
            "E": timestamp,
            "T": timestamp,
        }
        return {
            "provider": "BLOFIN",
            "route": route,
            "stream": topic,
            "symbol": symbol,
            "event_type": "priceUpdate",
            "received_at": datetime.now(timezone.utc).isoformat(),
            "payload": payload,
        }

    async def _publish(self, route, message):
        arg = message.get("arg")
        if not isinstance(arg, dict):
            return

        channel = arg.get("channel")
        instrument = arg.get("instId")
        if channel not in {DEPTH_CHANNEL, "tickers"} or instrument not in SYMBOL_BY_INSTRUMENT:
            return

        topic = f"{channel}.{instrument}"
        if channel == DEPTH_CHANNEL:
            event = self._orderbook_event(route, topic, message)
        else:
            event = self._ticker_event(route, topic, message)

        if event is None:
            return

        try:
            self.queue.put_nowait(event)
        except asyncio.QueueFull as exc:
            self.dropped_events += 1
            raise RuntimeError(
                "BloFin event queue overflow; consumer must resynchronise."
            ) from exc

        self.last_received[route] = time.monotonic()

    async def _connection_loop(self, route):
        delay = RECONNECT_MIN_SECONDS

        while self.running:
            try:
                self.connection_state[route] = "CONNECTING"
                url = self._url(route)

                async with connect(
                    url,
                    open_timeout=10,
                    close_timeout=10,
                    ping_interval=20,
                    ping_timeout=30,
                    max_queue=1000,
                ) as websocket:
                    await websocket.send(json.dumps({
                        "op": "subscribe",
                        "args": self._topics(route),
                    }))
                    self.connection_state[route] = "CONNECTED"
                    delay = RECONNECT_MIN_SECONDS
                    connected_at = time.monotonic()

                    log.info("BloFin %s stream connected", route)

                    while self.running:
                        if time.monotonic() - connected_at >= MAX_CONNECTION_AGE_SECONDS:
                            log.info("Rotating BloFin %s connection", route)
                            break

                        try:
                            raw = await asyncio.wait_for(
                                websocket.recv(),
                                timeout=5,
                            )
                        except asyncio.TimeoutError:
                            continue

                        message = json.loads(raw)

                        if isinstance(message, dict):
                            if message.get("event") == "error":
                                raise RuntimeError(
                                    f"BloFin stream error: {message.get('code')}"
                                )
                            await self._publish(route, message)

            except asyncio.CancelledError:
                raise

            except (
                ConnectionClosed,
                OSError,
                asyncio.TimeoutError,
                json.JSONDecodeError,
                RuntimeError,
                ValueError,
            ) as exc:
                self.reconnect_counts[route] += 1
                log.warning("BloFin %s stream disconnected: %s", route, exc)

            except Exception:
                self.reconnect_counts[route] += 1
                log.exception("Unexpected BloFin %s stream failure", route)

            finally:
                self.connection_state[route] = "DISCONNECTED"

            if self.running:
                await asyncio.sleep(delay)
                delay = min(delay * 2, RECONNECT_MAX_SECONDS)

        self.connection_state[route] = "STOPPED"

    async def resync(self, symbol=None):
        """Reconnect the public books feed to obtain fresh authoritative snapshots."""
        if not self.running:
            return
        if symbol is not None and symbol not in self.symbols:
            raise ValueError(f"Symbol not permitted by KINGS: {symbol}")

        async with self._resync_lock:
            if not self.running:
                return

            self.orderbook_update_ids.clear()
            public_tasks = [
                task for task in self.tasks
                if task.get_name() == "kings-blofin-public"
            ]
            for task in public_tasks:
                task.cancel()
            if public_tasks:
                await asyncio.gather(*public_tasks, return_exceptions=True)
            self.tasks = [task for task in self.tasks if task not in public_tasks]

            if self.running:
                self.tasks.append(
                    asyncio.create_task(
                        self._connection_loop("public"),
                        name="kings-blofin-public",
                    )
                )

    async def get_event(self):
        return await self.queue.get()

    def health(self):
        now = time.monotonic()
        feeds = {}

        for route in ("public", "market"):
            last = self.last_received.get(route)
            feeds[route] = {
                "state": self.connection_state[route],
                "last_received_seconds_ago": round(now - last, 2) if last else None,
                "reconnects": self.reconnect_counts[route],
            }

        return {
            "running": self.running,
            "symbols": list(self.symbols),
            "feeds": feeds,
            "queue_size": self.queue.qsize(),
            "queue_capacity": QUEUE_MAX_SIZE,
            "dropped_events": self.dropped_events,
        }

    async def stop(self):
        self.running = False

        for task in self.tasks:
            task.cancel()

        if self.tasks:
            await asyncio.gather(*self.tasks, return_exceptions=True)

        self.tasks.clear()

        for route in self.connection_state:
            self.connection_state[route] = "STOPPED"

        log.info("BloFin streams stopped")
