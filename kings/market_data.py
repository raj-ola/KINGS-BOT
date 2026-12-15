import asyncio
import logging
import random

import httpx
from .config import settings
from .models import Candle, SYMBOLS

log = logging.getLogger("kings.market_data")

REST_MAX_ATTEMPTS = 3
REST_RETRY_BASE_SECONDS = 0.5
REST_RETRY_MAX_SECONDS = 4.0


class BinanceFuturesClient:
    """Public-only Binance USDⓈ-M data client. No order endpoints exist here."""
    def __init__(self, client=None):
        self.base = settings.binance_base_url.rstrip("/")
        self.client = client or httpx.AsyncClient(
            timeout=15.0,
            headers={"User-Agent": "KINGS-V1/1.0"},
        )

    async def close(self):
        await self.client.aclose()

    async def _get(self, url, *, params=None):
        """GET with bounded retries for transient transport failures only."""
        for attempt in range(1, REST_MAX_ATTEMPTS + 1):
            try:
                return await self.client.get(url, params=params)

            except httpx.TransportError as exc:
                if attempt >= REST_MAX_ATTEMPTS:
                    log.error(
                        "Binance REST request exhausted %s attempts: %s",
                        REST_MAX_ATTEMPTS,
                        type(exc).__name__,
                    )
                    raise

                delay = min(
                    REST_RETRY_BASE_SECONDS * (2 ** (attempt - 1)),
                    REST_RETRY_MAX_SECONDS,
                )
                delay = random.uniform(delay * 0.5, delay)

                log.warning(
                    "Binance REST transport failure (%s, attempt %s/%s); "
                    "retrying in %.2fs.",
                    type(exc).__name__,
                    attempt,
                    REST_MAX_ATTEMPTS,
                    delay,
                )
                await asyncio.sleep(delay)

        raise RuntimeError("Unreachable REST retry state.")

    async def ticker(self, symbol: str) -> float:
        self._check_symbol(symbol)
        r = await self._get(f"{self.base}/fapi/v1/ticker/price", params={"symbol": symbol})
        r.raise_for_status()
        return float(r.json()["price"])

    async def depth_snapshot(self, symbol: str, limit: int = 1000) -> dict:
        """Fetch a USD-M Futures depth snapshot for local book synchronisation."""
        self._check_symbol(symbol)

        if limit not in (5, 10, 20, 50, 100, 500, 1000):
            raise ValueError("Unsupported Binance depth snapshot limit.")

        response = await self._get(
            f"{self.base}/fapi/v1/depth",
            params={"symbol": symbol, "limit": limit},
        )
        response.raise_for_status()
        snapshot = response.json()

        if not isinstance(snapshot, dict) or "lastUpdateId" not in snapshot:
            raise ValueError("Invalid Binance depth snapshot response.")

        if not isinstance(snapshot.get("bids"), list) or not isinstance(snapshot.get("asks"), list):
            raise ValueError("Binance depth snapshot is missing bids or asks.")

        return snapshot

    async def candles_4h(self, symbol: str, limit: int = 180) -> list[Candle]:
        self._check_symbol(symbol)
        r = await self._get(f"{self.base}/fapi/v1/klines",
                                  params={"symbol": symbol, "interval": "4h", "limit": limit})
        r.raise_for_status()
        rows = r.json()
        now_ms = int(__import__("time").time() * 1000)
        # Binance includes the currently forming candle. Exclude it.
        rows = [x for x in rows if int(x[6]) < now_ms]
        return [Candle(int(x[0]), float(x[1]), float(x[2]), float(x[3]),
                       float(x[4]), float(x[5]), int(x[6])) for x in rows]

    async def candles_interval(self, symbol: str, interval: str, limit: int = 120) -> list[Candle]:
        """Fetch completed candles for approved higher/lower context intervals."""
        self._check_symbol(symbol)
        allowed = {"1h", "1d", "3d", "1w", "1M"}
        if interval not in allowed:
            raise ValueError("Unsupported KINGS context timeframe.")
        if not 30 <= limit <= 500:
            raise ValueError("Context candle limit must be between 30 and 500.")
        response = await self._get(
            f"{self.base}/fapi/v1/klines",
            params={"symbol": symbol, "interval": interval, "limit": limit},
        )
        response.raise_for_status()
        rows = response.json()
        now_ms = int(__import__("time").time() * 1000)
        rows = [row for row in rows if int(row[6]) < now_ms]
        return [
            Candle(int(row[0]), float(row[1]), float(row[2]), float(row[3]),
                   float(row[4]), float(row[5]), int(row[6]))
            for row in rows
        ]

    @staticmethod
    def _check_symbol(symbol: str):
        if symbol not in SYMBOLS:
            raise ValueError(f"Symbol not permitted by KINGS: {symbol}")
