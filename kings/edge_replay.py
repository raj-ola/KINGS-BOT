"""Chronological, observation-only replay validation for KINGS evidence.

This module validates replay inputs and produces deterministic evidence-window
partitions. It deliberately does not import or execute KINGS strategy code.
Future strategy-specific replay adapters may consume its validated output.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Iterable, Mapping


POST_ENTRY_FIELDS = frozenset({
    "outcome", "exit_price", "closed_at", "mfe", "mae", "realized_pnl",
})


def _json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, default=str, separators=(",", ":"))


def _timestamp(value: Any) -> datetime:
    if value is None:
        raise ValueError("Replay records require a timestamp")
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


@dataclass(frozen=True)
class ReplayWindow:
    """Non-overlapping chronological train and evaluation windows."""

    train_start: datetime
    train_end: datetime
    evaluation_start: datetime
    evaluation_end: datetime

    def __post_init__(self) -> None:
        values = tuple(value.astimezone(timezone.utc) for value in (
            self.train_start, self.train_end, self.evaluation_start, self.evaluation_end,
        ))
        if not (values[0] < values[1] <= values[2] < values[3]):
            raise ValueError("Replay windows must be chronological and non-overlapping")


class ReplayLeakageError(ValueError):
    """Raised when replay input contains data unavailable at decision time."""


def validate_and_partition(
    records: Iterable[Mapping[str, Any]],
    window: ReplayWindow,
    *,
    decision_field: str = "decision_at",
    available_field: str = "available_at",
    post_entry_fields: frozenset[str] = POST_ENTRY_FIELDS,
) -> dict[str, Any]:
    """Validate records and partition them without executing strategy logic.

    A record's ``available_at`` must not be later than its ``decision_at``.
    Post-entry fields are forbidden on records marked ``qualification`` or
    ``input`` because they would leak outcomes into signal qualification.
    """
    normalized: list[dict[str, Any]] = []
    leakage: list[dict[str, Any]] = []
    for index, original in enumerate(records):
        record = dict(original)
        try:
            decision_at = _timestamp(record.get(decision_field))
            available_at = _timestamp(record.get(available_field, record.get(decision_field)))
        except ValueError as exc:
            leakage.append({"index": index, "reason": str(exc)})
            continue
        if available_at > decision_at:
            leakage.append({
                "index": index,
                "reason": "available_at_after_decision_at",
                "available_at": available_at.isoformat(),
                "decision_at": decision_at.isoformat(),
            })
        record_kind = str(record.get("record_kind", "observation")).lower()
        leaked_fields = sorted(field for field in post_entry_fields if field in record and record[field] is not None)
        if record_kind in {"input", "qualification", "signal_input"} and leaked_fields:
            leakage.append({
                "index": index,
                "reason": "post_entry_field_in_qualification_input",
                "fields": leaked_fields,
            })
        record["decision_at"] = decision_at.isoformat()
        record["available_at"] = available_at.isoformat()
        normalized.append(record)

    if leakage:
        raise ReplayLeakageError(_json({"leakage_count": len(leakage), "findings": leakage}))

    train = [record for record in normalized if window.train_start <= _timestamp(record[decision_field]) < window.train_end]
    evaluation = [record for record in normalized if window.evaluation_start <= _timestamp(record[decision_field]) < window.evaluation_end]
    excluded = len(normalized) - len(train) - len(evaluation)
    ordered = sorted(normalized, key=lambda record: (record[decision_field], _json(record)))
    fingerprint = hashlib.sha256(_json(ordered).encode("utf-8")).hexdigest()
    return {
        "replay_schema_version": "1.0",
        "train_count": len(train),
        "evaluation_count": len(evaluation),
        "excluded_count": excluded,
        "train": train,
        "evaluation": evaluation,
        "leakage_checks": {"passed": True, "finding_count": 0},
        "input_fingerprint": fingerprint,
    }
