
import asyncio
import json
import logging
import time
from datetime import datetime, timezone

from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed

from .models import SYMBOLS

log = logging.getLogger("kings.binance_streams")

BASE_URL = "wss://fstream.binance.com"

RECONNECT_MIN_SECONDS = 1
RECONNECT_MAX_SECONDS = 60
MAX_CONNECTION_AGE_SECONDS = 23 * 60 * 60 + 50 * 60
QUEUE_MAX_SIZE = 10000


class BinanceStreamClient:
    """Public Binance USD-M market stream collector.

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
        self.dropped_events = 0

    @staticmethod
    def _stream_names(symbols):
        names = []

        for symbol in symbols:
            name = symbol.lower()
            names.extend([
                f"{name}@depth@100ms",
                f"{name}@aggTrade",
                f"{name}@markPrice@1s",
                f"{name}@forceOrder",
            ])

        return names

    def _url(self, route):
        if route == "public":
            streams = [
                f"{symbol.lower()}@depth@100ms"
                for symbol in self.symbols
            ]
        elif route == "market":
            streams = []

            for symbol in self.symbols:
                name = symbol.lower()
                streams.extend([
                    f"{name}@aggTrade",
                    f"{name}@markPrice@1s",
                    f"{name}@forceOrder",
                ])
        else:
            raise ValueError(f"Unsupported Binance route: {route}")

        return (
            f"{BASE_URL}/{route}/stream?streams="
            + "/".join(streams)
        )

    async def start(self):
        if self.running:
            return

        self.running = True
        self.started_at = time.monotonic()

        try:
            self.tasks.append(
                asyncio.create_task(
                    self._connection_loop("public"),
                    name="kings-binance-public",
                )
            )
            self.tasks.append(
                asyncio.create_task(
                    self._connection_loop("market"),
                    name="kings-binance-market",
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
            "Binance streams starting for symbols: %s",
            ", ".join(self.symbols),
        )

    async def _publish(self, route, message):
        stream = message.get("stream")
        payload = message.get("data", message)

        if not isinstance(payload, dict):
            return

        symbol = payload.get("s")

        # Binance forceOrder events keep the symbol inside order object "o".
        if symbol is None and payload.get("e") == "forceOrder":
            order = payload.get("o", {})
            if isinstance(order, dict):
                symbol = order.get("s")

        if symbol not in self.symbols:
            return

        received_at = datetime.now(timezone.utc).isoformat()

        event = {
            "provider": "BINANCE",
            "route": route,
            "stream": stream,
            "symbol": symbol,
            "event_type": payload.get("e"),
            "received_at": received_at,
            "payload": payload,
        }

        try:
            self.queue.put_nowait(event)
        except asyncio.QueueFull as exc:
            self.dropped_events += 1
            raise RuntimeError(
                "Binance event queue overflow; consumer must resynchronise."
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
                    self.connection_state[route] = "CONNECTED"
                    delay = RECONNECT_MIN_SECONDS
                    connected_at = time.monotonic()

                    log.info(
                        "Binance %s stream connected",
                        route,
                    )

                    while self.running:
                        if (
                            time.monotonic() - connected_at
                            >= MAX_CONNECTION_AGE_SECONDS
                        ):
                            log.info(
                                "Rotating Binance %s connection",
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
                            if "code" in message and "msg" in message:
                                raise RuntimeError(
                                    f"Binance stream error: {message}"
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
            ) as exc:
                self.reconnect_counts[route] += 1

                log.warning(
                    "Binance %s stream disconnected: %s",
                    route,
                    exc,
                )

            except Exception:
                self.reconnect_counts[route] += 1
                log.exception(
                    "Unexpected Binance %s stream failure",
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

        log.info("Binance streams stopped")
