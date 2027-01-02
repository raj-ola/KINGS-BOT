"""Lean, read-only contract validation for PEIR Edge snapshots.

This module validates data supplied to the isolated KINGS Edge Refiner. It has
no network client, credential access, or PEIR write path. A valid record may
still be marked ``INSUFFICIENT_EVIDENCE`` when provenance or measurement
coverage is incomplete.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Mapping


PEIR_EDGE_CONTRACT_VERSION = "edge-performance.v1"
SUPPORTED_CONTRACT_VERSIONS = frozenset({PEIR_EDGE_CONTRACT_VERSION})
APPROVED_INSTRUMENTS = frozenset({"NEARUSDT", "AAVEUSDT"})
APPROVED_DIRECTIONS = frozenset({"LONG", "SHORT"})
PROVENANCE_VALUES = {
    "BOT_ATTESTED",
    "PEIR_RECORDED",
    "INDEPENDENTLY_VERIFIED",
    "UNVERIFIED",
}
REQUIRED_FIELDS = (
    "contract_version",
    "source_bot",
    "snapshot_id",
    "edge_id",
    "edge_version",
    "measured_at",
    "sample_count",
    "closed_trades",
    "status",
    "deployment_status",
    "source",
)
NORMALIZED_FIELDS = (
    "contract_version",
    "source_bot",
    "snapshot_id",
    "edge_id",
    "edge_version",
    "strategy_ref",
    "artifact_digest",
    "baseline_id",
    "dataset_hash",
    "measured_at",
    "period_start",
    "period_end",
    "sample_count",
    "closed_trades",
    "realized_pnl",
    "unrealized_pnl",
    "win_rate",
    "max_drawdown",
    "profit_factor",
    "status",
    "deployment_status",
    "source",
    "instrument_scope",
    "direction_scope",
    "timeframe_scope",
    "outcome_refs",
    "notes",
)


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def _raw_hash(record: Mapping[str, Any]) -> str:
    return hashlib.sha256(canonical_json(dict(record)).encode("utf-8")).hexdigest()


def _timestamp(value: Any, field: str, errors: list[str]) -> str | None:
    if value in (None, ""):
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        errors.append(f"{field} must be an ISO-8601 timestamp")
        return None
    if parsed.tzinfo is None:
        errors.append(f"{field} must include a timezone")
        return None
    return parsed.astimezone(timezone.utc).isoformat()


def _non_negative_integer(value: Any, field: str, errors: list[str]) -> int | None:
    if isinstance(value, bool):
        errors.append(f"{field} must be a non-negative integer")
        return None
    if isinstance(value, int):
        number = value
    elif isinstance(value, str) and value.strip().isdigit():
        number = int(value.strip())
    else:
        errors.append(f"{field} must be a non-negative integer")
        return None
    if number < 0:
        errors.append(f"{field} must be a non-negative integer")
        return None
    return number


def _scope_values(value: Any, field: str, errors: list[str]) -> list[str] | None:
    if value in (None, ""):
        return None
    if isinstance(value, str):
        values = [value]
    elif isinstance(value, (list, tuple, set)):
        values = list(value)
    else:
        errors.append(f"{field} must be a string or a list of strings")
        return None
    normalized = [str(item).strip().upper() for item in values if str(item).strip()]
    if not normalized:
        errors.append(f"{field} must not be empty")
    return normalized


@dataclass(frozen=True)
class EdgeSnapshotValidation:
    accepted: bool
    validation_status: str
    provenance_status: str
    raw_hash: str
    snapshot_key: str
    normalized: dict[str, Any]
    errors: tuple[str, ...]
    warnings: tuple[str, ...]

    def as_dict(self) -> dict[str, Any]:
        return {
            "accepted": self.accepted,
            "validation_status": self.validation_status,
            "provenance_status": self.provenance_status,
            "raw_hash": self.raw_hash,
            "snapshot_key": self.snapshot_key,
            "normalized": self.normalized,
            "errors": list(self.errors),
            "warnings": list(self.warnings),
        }


def validate_peir_edge_snapshot(
    record: Mapping[str, Any], *, expected_source_bot: str = "KINGS"
) -> EdgeSnapshotValidation:
    """Validate one PEIR Edge snapshot without asserting profitability.

    Missing optional provenance/outcome fields produce an accepted but
    ``INSUFFICIENT_EVIDENCE`` record. Structural and attribution failures are
    rejected. The raw hash is calculated before normalization so the original
    supplied record remains auditable.
    """

    if not isinstance(record, Mapping):
        raise TypeError("PEIR Edge snapshot must be a mapping")

    raw = dict(record)
    raw_hash = _raw_hash(raw)
    errors: list[str] = []
    warnings: list[str] = []
    missing = [field for field in REQUIRED_FIELDS if raw.get(field) in (None, "")]
    errors.extend(f"missing required field: {field}" for field in missing)

    contract_version = str(raw.get("contract_version", ""))
    if contract_version not in SUPPORTED_CONTRACT_VERSIONS:
        errors.append(
            f"contract_version must be one of {sorted(SUPPORTED_CONTRACT_VERSIONS)}"
        )

    source_bot = str(raw.get("source_bot", ""))
    if source_bot and source_bot != expected_source_bot:
        errors.append(f"source_bot must be {expected_source_bot}")

    instrument_scope = _scope_values(raw.get("instrument_scope"), "instrument_scope", errors)
    if instrument_scope and not set(instrument_scope).issubset(APPROVED_INSTRUMENTS):
        errors.append(f"instrument_scope must be limited to {sorted(APPROVED_INSTRUMENTS)}")
    direction_scope = _scope_values(raw.get("direction_scope"), "direction_scope", errors)
    if direction_scope and not set(direction_scope).issubset(APPROVED_DIRECTIONS):
        errors.append(f"direction_scope must be limited to {sorted(APPROVED_DIRECTIONS)}")

    snapshot_id = str(raw.get("snapshot_id", ""))
    if snapshot_id and len(snapshot_id) > 128:
        errors.append("snapshot_id exceeds 128 characters")

    measured_at = _timestamp(raw.get("measured_at"), "measured_at", errors)
    period_start = _timestamp(raw.get("period_start"), "period_start", errors)
    period_end = _timestamp(raw.get("period_end"), "period_end", errors)
    if period_start and period_end and period_end < period_start:
        errors.append("period_end must not precede period_start")

    sample_count = _non_negative_integer(raw.get("sample_count"), "sample_count", errors)
    closed_trades = _non_negative_integer(raw.get("closed_trades"), "closed_trades", errors)
    if sample_count is not None and closed_trades is not None and closed_trades > sample_count:
        errors.append("closed_trades must not exceed sample_count")

    provenance = str(raw.get("source", "UNVERIFIED")).upper()
    if provenance not in PROVENANCE_VALUES:
        errors.append(f"source must be one of {sorted(PROVENANCE_VALUES)}")

    if not period_start or not period_end:
        warnings.append("measurement period is incomplete")
    for field in ("artifact_digest", "baseline_id", "dataset_hash"):
        if not raw.get(field):
            warnings.append(f"{field} is unavailable")
    for field in ("instrument_scope", "direction_scope", "timeframe_scope"):
        if not raw.get(field):
            warnings.append(f"{field} is unavailable")
    if closed_trades and raw.get("realized_pnl") is None:
        warnings.append("realized_pnl is required when closed_trades is non-zero")
    if provenance == "BOT_ATTESTED":
        warnings.append("performance values are bot-attested, not independently verified")
    if sample_count == 0:
        warnings.append("sample_count is zero")

    normalized = {
        "contract_version": contract_version,
        **{field: raw[field] for field in NORMALIZED_FIELDS if field in raw},
    }
    normalized["source_bot"] = source_bot
    normalized["snapshot_id"] = snapshot_id
    normalized["measured_at"] = measured_at
    normalized["period_start"] = period_start
    normalized["period_end"] = period_end
    normalized["sample_count"] = sample_count
    normalized["closed_trades"] = closed_trades
    normalized["source"] = provenance

    validation_status = "INVALID" if errors else ("INSUFFICIENT_EVIDENCE" if warnings else "VALID")
    snapshot_key = snapshot_id or f"rejected:{raw_hash}"
    return EdgeSnapshotValidation(
        accepted=not errors,
        validation_status=validation_status,
        provenance_status=provenance,
        raw_hash=raw_hash,
        snapshot_key=snapshot_key,
        normalized=normalized,
        errors=tuple(errors),
        warnings=tuple(warnings),
    )
