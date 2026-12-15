"""Versioned contracts for optional ecosystem intelligence providers.

These contracts deliberately do not create a runtime dependency on Hammer.
A provider is considered unavailable until a concrete adapter is configured
and its payload passes validation and freshness checks.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from ..models import SYMBOLS


@dataclass(frozen=True)
class LiquidationIntelligence:
    schema_version: str
    provider: str
    symbol: str
    generated_at: str
    bias: str
    long_liquidation_usd: float | None = None
    short_liquidation_usd: float | None = None
    zones: tuple[dict[str, Any], ...] = ()

    @classmethod
    def from_payload(cls, payload: dict[str, Any], max_age_seconds: int = 300):
        if not isinstance(payload, dict):
            raise ValueError("Intelligence payload must be an object.")
        symbol = payload.get("symbol")
        if symbol not in SYMBOLS:
            raise ValueError("Intelligence symbol is outside KINGS allowlist.")
        if payload.get("schema_version") != "1.0":
            raise ValueError("Unsupported intelligence schema version.")
        provider = payload.get("provider")
        if not isinstance(provider, str) or not provider.strip():
            raise ValueError("Intelligence provider is required.")
        generated_at = payload.get("generated_at")
        if not isinstance(generated_at, str):
            raise ValueError("generated_at must be an ISO-8601 timestamp.")
        try:
            stamp = datetime.fromisoformat(generated_at.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("generated_at is not valid ISO-8601.") from exc
        if stamp.tzinfo is None:
            raise ValueError("generated_at must include a timezone.")
        age = (datetime.now(timezone.utc) - stamp.astimezone(timezone.utc)).total_seconds()
        if age < -30 or age > max_age_seconds:
            raise ValueError("Intelligence payload is stale or future-dated.")
        bias = payload.get("bias", "NEUTRAL")
        if bias not in {"LONG_LIQUIDATIONS", "SHORT_LIQUIDATIONS", "BALANCED", "NEUTRAL"}:
            raise ValueError("Unsupported liquidation intelligence bias.")
        zones = payload.get("zones", [])
        if not isinstance(zones, list) or any(not isinstance(item, dict) for item in zones):
            raise ValueError("zones must be a list of objects.")
        return cls(
            schema_version="1.0", provider=provider.strip(), symbol=symbol,
            generated_at=generated_at, bias=bias,
            long_liquidation_usd=_optional_nonnegative(payload.get("long_liquidation_usd")),
            short_liquidation_usd=_optional_nonnegative(payload.get("short_liquidation_usd")),
            zones=tuple(zones),
        )


def _optional_nonnegative(value):
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        raise ValueError("Liquidation amounts must be non-negative numbers.")
    return float(value)
