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


class BybitLinearClient:
    """Public-only Bybit V5 linear market-data client.

    This client has no account, order, position, or withdrawal endpoints.
    It is intentionally limited to the KINGS symbol allowlist.
    """

    def __init__(self, client=None):
        self.base = settings.bybit_base_url.rstrip("/")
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
                        "Bybit REST request exhausted %s attempts: %s",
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
                    "Bybit REST transport failure (%s, attempt %s/%s); "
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
            raise ValueError("Bybit response is not valid JSON.") from exc

        if not isinstance(body, dict) or body.get("retCode") != 0:
            code = body.get("retCode") if isinstance(body, dict) else None
            message = body.get("retMsg") if isinstance(body, dict) else None
            raise ValueError(f"Bybit API error: {code} {message}")

        result = body.get("result")
        if not isinstance(result, dict):
            raise ValueError("Bybit response is missing its result object.")

        return result

    async def ticker(self, symbol: str) -> float:
        self._check_symbol(symbol)
        response = await self._get(
            f"{self.base}/v5/market/tickers",
            params={"category": "linear", "symbol": symbol},
        )
        result = self._result(response)
        rows = result.get("list")
        if not isinstance(rows, list) or not rows:
            raise ValueError("Bybit ticker response has no rows.")

        row = rows[0]
        if not isinstance(row, dict) or row.get("symbol") != symbol:
            raise ValueError("Bybit ticker response symbol mismatch.")

        try:
            price = float(row["lastPrice"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("Bybit ticker response has an invalid last price.") from exc

        if not math.isfinite(price) or price <= 0:
            raise ValueError("Bybit ticker response has a non-positive last price.")

        return price

    async def depth_snapshot(self, symbol: str, limit: int = 200) -> dict:
        """Fetch a Bybit V5 linear order-book snapshot for local synchronisation."""
        self._check_symbol(symbol)

        if limit not in (1, 50, 200, 1000):
            raise ValueError("Unsupported Bybit depth snapshot limit.")

        response = await self._get(
            f"{self.base}/v5/market/orderbook",
            params={"category": "linear", "symbol": symbol, "limit": limit},
        )
        result = self._result(response)

        try:
            update_id = int(result["u"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("Invalid Bybit order-book update ID.") from exc

        bids = result.get("b")
        asks = result.get("a")
        if not isinstance(bids, list) or not isinstance(asks, list):
            raise ValueError("Bybit order-book response is missing bids or asks.")

        return {
            "lastUpdateId": update_id,
            "bids": bids,
            "asks": asks,
        }

    async def candles_4h(self, symbol: str, limit: int = 180) -> list[Candle]:
        self._check_symbol(symbol)
        rows = await self._kline_rows(symbol, interval="240", limit=limit)
        return self._completed_candles(rows, interval="4h")

    async def candles_interval(self, symbol: str, interval: str, limit: int = 120) -> list[Candle]:
        """Fetch completed candles for approved higher/lower context intervals.

        Bybit V5 has daily candles but no native 3-day interval. KINGS's
        approved 3D context is therefore assembled from three complete UTC
        daily candles without changing the strategy's requested timeframes.
        """
        self._check_symbol(symbol)
        allowed = {"1h", "1d", "3d", "1w", "1M"}
        if interval not in allowed:
            raise ValueError("Unsupported KINGS context timeframe.")
        if not 30 <= limit <= 500:
            raise ValueError("Context candle limit must be between 30 and 500.")

        if interval == "3d":
            rows = await self._kline_rows(
                symbol,
                interval="D",
                limit=min(1000, limit * 3 + 3),
            )
            daily = self._completed_candles(rows, interval="1d")
            return self._aggregate_three_day_candles(daily, limit=limit)

        bybit_interval = {
            "1h": "60",
            "1d": "D",
            "1w": "W",
            "1M": "M",
        }[interval]
        rows = await self._kline_rows(
            symbol,
            interval=bybit_interval,
            limit=limit,
        )
        return self._completed_candles(rows, interval=interval)

    async def _kline_rows(self, symbol: str, *, interval: str, limit: int):
        response = await self._get(
            f"{self.base}/v5/market/kline",
            params={
                "category": "linear",
                "symbol": symbol,
                "interval": interval,
                "limit": limit,
            },
        )
        result = self._result(response)
        rows = result.get("list")
        if not isinstance(rows, list):
            raise ValueError("Bybit kline response has no list.")
        return rows

    @classmethod
    def _completed_candles(cls, rows, *, interval: str) -> list[Candle]:
        now_ms = int(time.time() * 1000)
        candles = []
        for row in rows:
            candle = cls._parse_kline_row(row, interval=interval)
            if candle.close_time < now_ms:
                candles.append(candle)
        return sorted(candles, key=lambda candle: candle.open_time)

    @classmethod
    def _parse_kline_row(cls, row, *, interval: str) -> Candle:
        if not isinstance(row, (list, tuple)) or len(row) < 6:
            raise ValueError("Bybit kline row is malformed.")

        try:
            open_time = int(row[0])
            values = [float(row[index]) for index in range(1, 6)]
        except (TypeError, ValueError) as exc:
            raise ValueError("Bybit kline row contains invalid numeric values.") from exc

        if open_time < 0 or any(not math.isfinite(value) for value in values):
            raise ValueError("Bybit kline row contains non-finite values.")

        close_time = cls._close_time(open_time, interval)
        return Candle(
            open_time,
            values[0],
            values[1],
            values[2],
            values[3],
            values[4],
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

    @classmethod
    def _aggregate_three_day_candles(cls, daily: list[Candle], *, limit: int) -> list[Candle]:
        groups = {}
        for candle in daily:
            day_start = candle.open_time - candle.open_time % DAY_MS
            bucket_start = day_start - ((day_start // DAY_MS) % 3) * DAY_MS
            groups.setdefault(bucket_start, []).append(candle)

        result = []
        for bucket_start in sorted(groups):
            rows = sorted(groups[bucket_start], key=lambda candle: candle.open_time)
            expected = [bucket_start + offset * DAY_MS for offset in range(3)]
            if [row.open_time for row in rows] != expected:
                continue
            result.append(Candle(
                bucket_start,
                rows[0].open,
                max(row.high for row in rows),
                min(row.low for row in rows),
                rows[-1].close,
                sum(row.volume for row in rows),
                bucket_start + 3 * DAY_MS - 1,
            ))

        return result[-limit:]

    @staticmethod
    def _check_symbol(symbol: str):
        if symbol not in SYMBOLS:
            raise ValueError(f"Symbol not permitted by KINGS: {symbol}")
