from datetime import datetime, timezone

import pytest

from kings.edge_replay import ReplayLeakageError, ReplayWindow, validate_and_partition


def window():
    return ReplayWindow(
        train_start=datetime(2026, 1, 1, tzinfo=timezone.utc),
        train_end=datetime(2026, 2, 1, tzinfo=timezone.utc),
        evaluation_start=datetime(2026, 2, 1, tzinfo=timezone.utc),
        evaluation_end=datetime(2026, 3, 1, tzinfo=timezone.utc),
    )


def test_replay_partitions_chronologically_and_is_deterministic():
    records = [
        {"id": "eval", "decision_at": "2026-02-10T00:00:00Z", "available_at": "2026-02-10T00:00:00Z"},
        {"id": "train", "decision_at": "2026-01-10T00:00:00Z", "available_at": "2026-01-10T00:00:00Z"},
        {"id": "outside", "decision_at": "2026-03-10T00:00:00Z", "available_at": "2026-03-10T00:00:00Z"},
    ]
    first = validate_and_partition(records, window())
    second = validate_and_partition(list(reversed(records)), window())
    assert [row["id"] for row in first["train"]] == ["train"]
    assert [row["id"] for row in first["evaluation"]] == ["eval"]
    assert first["excluded_count"] == 1
    assert first["input_fingerprint"] == second["input_fingerprint"]
    assert first["leakage_checks"] == {"passed": True, "finding_count": 0}


def test_replay_rejects_data_available_after_decision():
    with pytest.raises(ReplayLeakageError, match="available_at_after_decision_at"):
        validate_and_partition([
            {
                "decision_at": "2026-02-10T00:00:00Z",
                "available_at": "2026-02-10T00:01:00Z",
            }
        ], window())


def test_replay_rejects_post_entry_fields_in_qualification_input():
    with pytest.raises(ReplayLeakageError, match="post_entry_field_in_qualification_input"):
        validate_and_partition([
            {
                "record_kind": "qualification",
                "decision_at": "2026-01-10T00:00:00Z",
                "available_at": "2026-01-10T00:00:00Z",
                "outcome": "WIN",
            }
        ], window())


def test_replay_rejects_overlapping_windows():
    with pytest.raises(ValueError, match="chronological"):
        ReplayWindow(
            train_start=datetime(2026, 1, 1, tzinfo=timezone.utc),
            train_end=datetime(2026, 2, 1, tzinfo=timezone.utc),
            evaluation_start=datetime(2026, 1, 31, tzinfo=timezone.utc),
            evaluation_end=datetime(2026, 3, 1, tzinfo=timezone.utc),
        )
