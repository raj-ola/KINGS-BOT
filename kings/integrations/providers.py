"""Optional read-only market-intelligence provider adapters.

No trading/account endpoints are implemented. Credentials are accepted only
from environment-backed settings and are never included in logs.
"""
from __future__ import annotations

import logging
import math
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

from ..models import SYMBOLS
from .contracts import LiquidationIntelligence

log = logging.getLogger("kings.integrations.providers")
BLOCKMETRIC_BASE = "https://api.blockmetric.io/v1"
BINGX_BASE = "https://open-api.bingx.com"


class ProviderError(RuntimeError):
    pass


class BlockmetricClient:
    """Read-only Blockmetric REST adapter."""
    def __init__(self, api_key: str = "", client: httpx.AsyncClient | None = None):
        self.api_key = api_key.strip()
        self.client = client or httpx.AsyncClient(timeout=12.0, headers={"User-Agent": "KINGS-V1.1"})
        self._owns_client = client is None

    async def close(self):
        if self._owns_client:
            await self.client.aclose()

    async def _get(self, path: str, params: dict | None = None) -> dict[str, Any]:
        headers = {"Accept": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        else:
            headers["X-Blockmetric-Access"] = "public"
        try:
            response = await self.client.get(f"{BLOCKMETRIC_BASE}{path}", params=params, headers=headers)
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ProviderError(f"Blockmetric request failed ({type(exc).__name__}).") from exc
        if not isinstance(payload, dict):
            raise ProviderError("Blockmetric returned a non-object response.")
        meta = payload.get("meta")
        if isinstance(meta, dict):
            licence = meta.get("license")
            if isinstance(licence, dict) and licence.get("id") == "keyless":
                log.info("Blockmetric keyless data requires attribution: Data by Blockmetric.")
        return payload

    async def markets(self) -> dict[str, Any]:
        return await self._get("/markets")

    async def liquidation_summary(self, hours: int = 24, coin: str | None = None) -> dict[str, Any]:
        if not 1 <= hours <= 168:
            raise ValueError("hours must be between 1 and 168")
        params = {"hours": hours}
        if coin is not None:
            if coin.upper() not in {"NEAR", "AAVE"}:
                raise ValueError("Blockmetric coin is outside KINGS allowlist.")
            params["coin"] = coin.upper()
        return await self._get("/liquidations/summary", params)

    async def status(self) -> dict[str, Any]:
        return await self._get("/status")


class BingXSwapClient:
    """Public, read-only BingX USD-M perpetual market-data adapter."""
    def __init__(self, client: httpx.AsyncClient | None = None):
        self.client = client or httpx.AsyncClient(timeout=12.0, headers={"User-Agent": "KINGS-V1.1"})
        self._owns_client = client is None

    async def close(self):
        if self._owns_client:
            await self.client.aclose()

    @staticmethod
    def _symbol(symbol: str) -> str:
        if symbol not in SYMBOLS:
            raise ValueError(f"Symbol not permitted by KINGS: {symbol}")
        return symbol.replace("USDT", "-USDT")

    async def _get(self, path: str, params: dict | None = None) -> dict[str, Any]:
        try:
            response = await self.client.get(f"{BINGX_BASE}{path}", params=params)
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ProviderError(f"BingX request failed ({type(exc).__name__}).") from exc
        if not isinstance(payload, dict) or payload.get("code") != 0:
            raise ProviderError("BingX returned an unsuccessful or malformed response.")
        return payload

    async def ticker(self, symbol: str) -> dict[str, Any]:
        return await self._get("/openApi/swap/v1/ticker/price", {"symbol": self._symbol(symbol)})

    async def premium_index(self, symbol: str) -> dict[str, Any]:
        return await self._get("/openApi/swap/v2/quote/premiumIndex", {"symbol": self._symbol(symbol)})

    async def open_interest(self, symbol: str) -> dict[str, Any]:
        return await self._get("/openApi/swap/v2/quote/openInterest", {"symbol": self._symbol(symbol)})

    async def klines(self, symbol: str, interval: str = "4h", limit: int = 200) -> dict[str, Any]:
        if interval not in {"1h", "4h", "1d", "3d", "1w", "1M"}:
            raise ValueError("Unsupported KINGS timeframe.")
        if not 1 <= limit <= 1440:
            raise ValueError("limit must be between 1 and 1440")
        return await self._get("/openApi/swap/v3/quote/klines", {
            "symbol": self._symbol(symbol), "interval": interval, "limit": limit,
        })


def normalize_liquidation_payload(payload: dict[str, Any], *, provider: str, symbol: str,
                                  generated_at: str) -> LiquidationIntelligence:
    """Normalize only explicitly mapped fields; never guess provider schemas."""
    if symbol not in SYMBOLS:
        raise ValueError("Symbol not permitted by KINGS.")
    normalized = dict(payload)
    normalized.update({"schema_version": "1.0", "provider": provider,
                       "symbol": symbol, "generated_at": generated_at})
    return LiquidationIntelligence.from_payload(normalized)




def normalize_blockmetric_summary(payload: dict[str, Any], *, symbol: str,
                                  max_age_seconds: int = 900) -> dict[str, Any]:
    """Map a coin summary, using event time or verified hourly data coverage.

    Blockmetric's ``updatedAt`` is the newest liquidation event in the window,
    not necessarily the response time. If no new liquidation occurred recently,
    accept an older event timestamp only when the complete 24-hour window and
    the latest hourly coverage are current.
    """
    if symbol not in SYMBOLS:
        raise ValueError("Symbol not permitted by KINGS.")
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), dict):
        raise ValueError("Blockmetric summary has no data object.")
    data = payload["data"]
    meta = payload.get("meta") if isinstance(payload.get("meta"), dict) else {}
    updated = data.get("updatedAt") or meta.get("updatedAt")
    now = datetime.now(timezone.utc)
    stamp = None
    if updated is not None:
        if not isinstance(updated, str):
            raise ValueError("Blockmetric timestamp is invalid.")
        try:
            stamp = datetime.fromisoformat(updated.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("Blockmetric timestamp is invalid.") from exc
        if stamp.tzinfo is None:
            raise ValueError("Blockmetric timestamp must include timezone.")
        stamp = stamp.astimezone(timezone.utc)
    event_age = (now - stamp).total_seconds() if stamp is not None else None
    if event_age is not None and event_age < -30:
        raise ValueError("Blockmetric summary is future-dated.")

    coverage_age = None
    raw_hours = data.get("hours")
    if raw_hours == 24:
        offline = data.get("offlineMinutes")
        offline_minutes = (
            0 if offline is None else
            offline if isinstance(offline, int) and not isinstance(offline, bool) else -1
        )
        covered_since_raw = data.get("coveredSince")
        series = data.get("series")
        if offline_minutes == 0 and isinstance(covered_since_raw, str) and isinstance(series, list):
            try:
                covered_since = datetime.fromisoformat(
                    covered_since_raw.replace("Z", "+00:00")
                )
                if covered_since.tzinfo is None:
                    raise ValueError
                full_window_covered = covered_since.astimezone(timezone.utc) <= now - timedelta(hours=24)
            except ValueError:
                full_window_covered = False
            latest_covered_hour = None
            for bucket in series:
                if not isinstance(bucket, dict):
                    continue
                long_value, short_value = bucket.get("longUsd"), bucket.get("shortUsd")
                if not all(
                    isinstance(value, (int, float))
                    and not isinstance(value, bool)
                    and math.isfinite(float(value))
                    and float(value) >= 0
                    for value in (long_value, short_value)
                ):
                    continue
                raw_time = bucket.get("t")
                if not isinstance(raw_time, str):
                    continue
                try:
                    bucket_time = datetime.fromisoformat(raw_time.replace("Z", "+00:00"))
                except ValueError:
                    continue
                if bucket_time.tzinfo is None:
                    continue
                bucket_time = bucket_time.astimezone(timezone.utc)
                if latest_covered_hour is None or bucket_time > latest_covered_hour:
                    latest_covered_hour = bucket_time
            if full_window_covered and latest_covered_hour is not None:
                candidate_age = (now - latest_covered_hour).total_seconds()
                if -30 <= candidate_age <= max_age_seconds + 3600:
                    coverage_age = max(0.0, candidate_age)

    event_is_fresh = event_age is not None and event_age <= max_age_seconds
    if not event_is_fresh and coverage_age is None:
        raise ValueError("Blockmetric summary is stale or lacks current window coverage.")

    # A nonzero event count with an event older than the reported window means
    # the provider response is internally inconsistent, even if its series is current.
    count = data.get("count")
    if stamp is None and isinstance(count, (int, float)) and count > 0:
        raise ValueError("Blockmetric summary has events but no update timestamp.")
    if (event_age is not None and event_age > 24 * 3600
            and isinstance(count, (int, float)) and count > 0):
        raise ValueError("Blockmetric event timestamp is outside the summary window.")
    long_usd, short_usd = data.get("longUsd"), data.get("shortUsd")
    for value in (long_usd, short_usd):
        if (isinstance(value, bool) or not isinstance(value, (int, float))
                or not math.isfinite(float(value)) or value < 0):
            raise ValueError("Blockmetric liquidation totals are invalid.")
    return {
        "symbol": symbol, "long_liquidation_usd": float(long_usd),
        "short_liquidation_usd": float(short_usd), "updated_at": updated,
        "age_seconds": round(event_age if event_is_fresh else coverage_age, 1),
        "event_age_seconds": round(event_age, 1) if event_age is not None else None,
        "coverage_age_seconds": round(coverage_age, 1) if coverage_age is not None else None,
        "freshness_basis": "RECENT_EVENT" if event_is_fresh else "CURRENT_24H_COVERAGE",
        "source": "Blockmetric",
        "attribution": (meta.get("attribution") or {}).get("text") if isinstance(meta.get("attribution"), dict) else None,
        "commercial": (meta.get("license") or {}).get("commercial") if isinstance(meta.get("license"), dict) else meta.get("commercial"),
    }


