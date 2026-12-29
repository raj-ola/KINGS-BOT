import asyncio
import calendar
import logging
import math
import random
import time
from datetime import datetime, timezone

import httpx

from .config import settings
from .models import Candle, SYMBOLS

log = logging.getLogger("kings.market_data")

REST_MAX_ATTEMPTS = 3
REST_RETRY_BASE_SECONDS = 0.5
REST_RETRY_MAX_SECONDS = 4.0
DAY_MS = 24 * 60 * 60 * 1000

INSTRUMENTS = {
    "NEARUSDT": "NEAR-USDT",
    "AAVEUSDT": "AAVE-USDT",
}


class BlofinFuturesClient:
    """Public-only BloFin USDT-margined futures market-data client.

    This client has no account, order, position, or withdrawal endpoints. It
    is intentionally limited to the KINGS symbol allowlist. BloFin's public
    REST order-book response has no sequence ID, so synchronized local books
    use the BloFin WebSocket snapshot/delta stream instead of this REST
    fallback.
    """

    supports_sequenced_snapshots = False

    def __init__(self, client=None):
        self.base = settings.blofin_rest_base_url.rstrip("/")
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
                        "BloFin REST request exhausted %s attempts: %s",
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
                    "BloFin REST transport failure (%s, attempt %s/%s); "
                    "retrying in %.2fs.",
                    type(exc).__name__,
                    attempt,
                    REST_MAX_ATTEMPTS,
                    delay,
                )
                await asyncio.sleep(delay)

        raise RuntimeError("Unreachable REST retry state.")

    @staticmethod
    def _result(response):
        response.raise_for_status()

        try:
            body = response.json()
        except ValueError as exc:
            raise ValueError("BloFin response is not valid JSON.") from exc

        if not isinstance(body, dict) or str(body.get("code")) != "0":
            code = body.get("code") if isinstance(body, dict) else None
            message = body.get("msg") if isinstance(body, dict) else None
            raise ValueError(f"BloFin API error: {code} {message}")

        data = body.get("data")
        if not isinstance(data, list):
            raise ValueError("BloFin response is missing its data array.")

        return data

    @classmethod
    def instrument_id(cls, symbol: str) -> str:
        cls._check_symbol(symbol)
        return INSTRUMENTS[symbol]

    async def ticker(self, symbol: str) -> float:
        instrument = self.instrument_id(symbol)
        response = await self._get(
            f"{self.base}/api/v1/market/tickers",
            params={"instId": instrument},
        )
        rows = self._result(response)
        if not rows:
            raise ValueError("BloFin ticker response has no rows.")

        row = rows[0]
        if not isinstance(row, dict) or row.get("instId") != instrument:
            raise ValueError("BloFin ticker response instrument mismatch.")

        try:
            price = float(row["last"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("BloFin ticker response has an invalid last price.") from exc

        if not math.isfinite(price) or price <= 0:
            raise ValueError("BloFin ticker response has a non-positive last price.")

        return price

    async def depth_snapshot(self, symbol: str, limit: int = 100) -> dict:
        """Fetch a read-only REST depth snapshot for diagnostics.

        BloFin does not return a sequence ID from this endpoint. The order
        book controller therefore synchronizes from the WebSocket `books`
        snapshot, which is sequence-aware.
        """
        instrument = self.instrument_id(symbol)

        if not 1 <= limit <= 100:
            raise ValueError("BloFin depth snapshot size must be between 1 and 100.")

        response = await self._get(
            f"{self.base}/api/v1/market/books",
            params={"instId": instrument, "size": limit},
        )
        rows = self._result(response)
        if not rows or not isinstance(rows[0], dict):
            raise ValueError("BloFin order-book response has no snapshot.")

        row = rows[0]
        if row.get("instId", instrument) != instrument:
            raise ValueError("BloFin order-book response instrument mismatch.")

        bids = row.get("bids")
        asks = row.get("asks")
        if not isinstance(bids, list) or not isinstance(asks, list):
            raise ValueError("BloFin order-book response is missing bids or asks.")

        try:
            timestamp = int(row["ts"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("Invalid BloFin order-book timestamp.") from exc

        return {
            "lastUpdateId": None,
            "bids": bids,
            "asks": asks,
            "timestamp": timestamp,
        }

    async def candles_4h(self, symbol: str, limit: int = 180) -> list[Candle]:
        self._check_symbol(symbol)
        rows = await self._kline_rows(symbol, bar="4H", limit=limit)
        return self._completed_candles(rows, interval="4h")

    async def candles_interval(self, symbol: str, interval: str, limit: int = 120) -> list[Candle]:
        """Fetch completed BloFin candles for approved context intervals."""
        self._check_symbol(symbol)
        bars = {
            "1h": "1H",
            "1d": "1D",
            "3d": "3D",
            "1w": "1W",
            "1M": "1M",
        }
        if interval not in bars:
            raise ValueError("Unsupported KINGS context timeframe.")
        if not 30 <= limit <= 1440:
            raise ValueError("Context candle limit must be between 30 and 1440.")

        rows = await self._kline_rows(
            symbol,
            bar=bars[interval],
            limit=limit,
        )
        return self._completed_candles(rows, interval=interval)

    async def _kline_rows(self, symbol: str, *, bar: str, limit: int):
        response = await self._get(
            f"{self.base}/api/v1/market/candles",
            params={
                "instId": self.instrument_id(symbol),
                "bar": bar,
                "limit": limit,
            },
        )
        return self._result(response)

    @classmethod
    def _completed_candles(cls, rows, *, interval: str) -> list[Candle]:
        now_ms = int(time.time() * 1000)
        candles = []
        for row in rows:
            candle = cls._parse_kline_row(row, interval=interval)
            confirmation = (
                row[8] if len(row) > 8
                else row[5] if len(row) > 5
                else None
            )
            if str(confirmation) == "1":
                candles.append(candle)
            elif confirmation is None and candle.close_time < now_ms:
                candles.append(candle)
        return sorted(candles, key=lambda candle: candle.open_time)

    @classmethod
    def _parse_kline_row(cls, row, *, interval: str) -> Candle:
        if not isinstance(row, (list, tuple)) or len(row) < 5:
            raise ValueError("BloFin candle row is malformed.")

        try:
            open_time = int(row[0])
            values = [float(row[index]) for index in range(1, 5)]
        except (TypeError, ValueError) as exc:
            raise ValueError("BloFin candle row contains invalid numeric values.") from exc

        if open_time < 0 or any(not math.isfinite(value) for value in values):
            raise ValueError("BloFin candle row contains non-finite values.")

        close_time = cls._close_time(open_time, interval)
        # BloFin currently returns OHLC, volume fields and confirm in the
        # nine-column response. Keep a compatibility fallback for the shorter
        # documented OHLC+confirm shape without treating confirm as volume.
        volume = 0.0
        if len(row) > 8:
            try:
                volume = float(row[5])
            except (TypeError, ValueError) as exc:
                raise ValueError("BloFin candle row contains invalid volume.") from exc
            if not math.isfinite(volume) or volume < 0:
                raise ValueError("BloFin candle row contains invalid volume.")
        return Candle(
            open_time,
            values[0],
            values[1],
            values[2],
            values[3],
            volume,
            close_time,
        )

    @staticmethod
    def _close_time(open_time: int, interval: str) -> int:
        durations = {
            "1h": 60 * 60 * 1000,
            "4h": 4 * 60 * 60 * 1000,
            "1d": DAY_MS,
            "1w": 7 * DAY_MS,
            "3d": 3 * DAY_MS,
        }
        if interval in durations:
            return open_time + durations[interval] - 1

        if interval == "1M":
            start = datetime.fromtimestamp(open_time / 1000, tz=timezone.utc)
            next_year = start.year + (1 if start.month == 12 else 0)
            next_month = 1 if start.month == 12 else start.month + 1
            next_start = datetime(
                next_year,
                next_month,
                1,
                tzinfo=timezone.utc,
            )
            return calendar.timegm(next_start.utctimetuple()) * 1000 - 1

        raise ValueError(f"Unsupported candle interval: {interval}")

    @staticmethod
    def _check_symbol(symbol: str):
        if symbol not in SYMBOLS:
            raise ValueError(f"Symbol not permitted by KINGS: {symbol}")
