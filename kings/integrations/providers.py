"""Optional read-only market-intelligence provider adapters.

No trading/account endpoints are implemented. Credentials are accepted only
from environment-backed settings and are never included in logs.
"""
from __future__ import annotations

import logging
import math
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
    """Map documented coin-filtered summary fields; reject missing/stale data."""
    if symbol not in SYMBOLS:
        raise ValueError("Symbol not permitted by KINGS.")
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), dict):
        raise ValueError("Blockmetric summary has no data object.")
    data = payload["data"]
    meta = payload.get("meta") if isinstance(payload.get("meta"), dict) else {}
    updated = data.get("updatedAt") or meta.get("updatedAt")
    if not isinstance(updated, str):
        raise ValueError("Blockmetric summary has no update timestamp.")
    from datetime import datetime, timezone
    try:
        stamp = datetime.fromisoformat(updated.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("Blockmetric timestamp is invalid.") from exc
    if stamp.tzinfo is None:
        raise ValueError("Blockmetric timestamp must include timezone.")
    age = (datetime.now(timezone.utc) - stamp.astimezone(timezone.utc)).total_seconds()
    if age < -30 or age > max_age_seconds:
        raise ValueError("Blockmetric summary is stale or future-dated.")
    long_usd, short_usd = data.get("longUsd"), data.get("shortUsd")
    for value in (long_usd, short_usd):
        if (isinstance(value, bool) or not isinstance(value, (int, float))
                or not math.isfinite(float(value)) or value < 0):
            raise ValueError("Blockmetric liquidation totals are invalid.")
    return {
        "symbol": symbol, "long_liquidation_usd": float(long_usd),
        "short_liquidation_usd": float(short_usd), "updated_at": updated,
        "age_seconds": round(age, 1), "source": "Blockmetric",
        "attribution": (meta.get("attribution") or {}).get("text") if isinstance(meta.get("attribution"), dict) else None,
        "commercial": (meta.get("license") or {}).get("commercial") if isinstance(meta.get("license"), dict) else meta.get("commercial"),
    }


