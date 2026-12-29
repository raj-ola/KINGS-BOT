import asyncio
import json
import logging
import time
from datetime import datetime, timezone

from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed

from .config import settings
from .models import SYMBOLS

log = logging.getLogger("kings.bybit_streams")

BASE_URL = settings.bybit_ws_url.rstrip("/")
DEPTH_LEVEL = 200

RECONNECT_MIN_SECONDS = 1
RECONNECT_MAX_SECONDS = 60
MAX_CONNECTION_AGE_SECONDS = 23 * 60 * 60 + 50 * 60
QUEUE_MAX_SIZE = 10000


class BybitStreamClient:
    """Public Bybit V5 linear market stream collector.

    This component only receives market data. It cannot place,
    amend, or cancel exchange orders.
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

    def _topics(self, route):
        if route == "public":
            return [
                f"orderbook.{DEPTH_LEVEL}.{symbol}"
                for symbol in self.symbols
            ]
        if route == "market":
            return [
                f"tickers.{symbol}"
                for symbol in self.symbols
            ]
        raise ValueError(f"Unsupported Bybit route: {route}")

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
                    name="kings-bybit-public",
                )
            )
            self.tasks.append(
                asyncio.create_task(
                    self._connection_loop("market"),
                    name="kings-bybit-market",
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
            "Bybit streams starting for symbols: %s",
            ", ".join(self.symbols),
        )

    @staticmethod
    def _integer(value, field):
        try:
            parsed = int(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Invalid Bybit {field}.") from exc
        if parsed < 0:
            raise ValueError(f"Invalid Bybit {field}.")
        return parsed

    def _orderbook_event(self, route, topic, message):
        data = message.get("data")
        if not isinstance(data, dict):
            return None

        symbol = data.get("s")
        if symbol is None:
            symbol = data.get("symbol")
        if symbol not in SYMBOLS:
            return None

        update_id = self._integer(data.get("u"), "order-book update ID")
        message_type = message.get("type")
        if message_type == "snapshot":
            # Bybit snapshots are authoritative. U is not an inclusive range
            # start here, so U=0 is an adapter-level bridge marker.
            first_id = 0
            previous_id = 0
        else:
            previous_id = self.orderbook_update_ids.get(symbol)
            if previous_id is None or update_id <= previous_id:
                return None
            first_id = previous_id + 1

        bids = data.get("b")
        asks = data.get("a")
        if not isinstance(bids, list) or not isinstance(asks, list):
            return None

        timestamp = message.get("ts")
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
            "T": data.get("cts", timestamp),
            "bybit_type": message_type,
        }
        self.orderbook_update_ids[symbol] = update_id
        return {
            "provider": "BYBIT",
            "route": route,
            "stream": topic,
            "symbol": symbol,
            "event_type": "depthUpdate",
            "received_at": datetime.now(timezone.utc).isoformat(),
            "payload": payload,
        }

    @classmethod
    def _ticker_event(cls, route, topic, message):
        data = message.get("data")
        if not isinstance(data, dict):
            return None

        symbol = data.get("symbol")
        if symbol not in SYMBOLS:
            return None

        mark_price = data.get("markPrice")
        if mark_price in (None, ""):
            return None

        timestamp = message.get("ts")
        try:
            timestamp = int(timestamp)
        except (TypeError, ValueError):
            timestamp = int(time.time() * 1000)

        payload = {
            "e": "markPriceUpdate",
            "s": symbol,
            "p": mark_price,
            "E": timestamp,
            "T": timestamp,
        }
        return {
            "provider": "BYBIT",
            "route": route,
            "stream": topic,
            "symbol": symbol,
            "event_type": "markPriceUpdate",
            "received_at": datetime.now(timezone.utc).isoformat(),
            "payload": payload,
        }

    async def _publish(self, route, message):
        topic = message.get("topic")
        if not isinstance(topic, str):
            return

        if topic.startswith("orderbook."):
            event = self._orderbook_event(route, topic, message)
        elif topic.startswith("tickers."):
            event = self._ticker_event(route, topic, message)
        else:
            return

        if event is None:
            return

        try:
            self.queue.put_nowait(event)
        except asyncio.QueueFull as exc:
            self.dropped_events += 1
            raise RuntimeError(
                "Bybit event queue overflow; consumer must resynchronise."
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

                    log.info(
                        "Bybit %s stream connected",
                        route,
                    )

                    while self.running:
                        if (
                            time.monotonic() - connected_at
                            >= MAX_CONNECTION_AGE_SECONDS
                        ):
                            log.info(
                                "Rotating Bybit %s connection",
                                route,
                            )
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
                            if (
                                message.get("success") is False
                                or message.get("retCode") not in (None, 0)
                            ):
                                raise RuntimeError(
                                    f"Bybit stream error: {message}"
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

                log.warning(
                    "Bybit %s stream disconnected: %s",
                    route,
                    exc,
                )

            except Exception:
                self.reconnect_counts[route] += 1
                log.exception(
                    "Unexpected Bybit %s stream failure",
                    route,
                )

            finally:
                self.connection_state[route] = "DISCONNECTED"

            if self.running:
                await asyncio.sleep(delay)
                delay = min(delay * 2, RECONNECT_MAX_SECONDS)

        self.connection_state[route] = "STOPPED"

    async def get_event(self):
        return await self.queue.get()

    def health(self):
        now = time.monotonic()
        feeds = {}

        for route in ("public", "market"):
            last = self.last_received.get(route)

            feeds[route] = {
                "state": self.connection_state[route],
                "last_received_seconds_ago": (
                    round(now - last, 2) if last else None
                ),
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
            await asyncio.gather(
                *self.tasks,
                return_exceptions=True,
            )

        self.tasks.clear()

        for route in self.connection_state:
            self.connection_state[route] = "STOPPED"

        log.info("Bybit streams stopped")
