import json

import pytest

from kings.edge_contract import validate_peir_edge_snapshot
from kings.edge_refiner import EdgeRefiner, EdgeRefinerConfig


def snapshot(**overrides):
    value = {
        "contract_version": "edge-performance.v1",
        "source_bot": "KINGS",
        "snapshot_id": "kings:edge:2027-01-01T10:00:00.000000_00:00",
        "edge_id": "kings-edge",
        "edge_version": "kings-edge.v1",
        "strategy_ref": "KINGS",
        "measured_at": "2027-01-01T10:00:00+00:00",
        "period_start": None,
        "period_end": None,
        "sample_count": 13,
        "closed_trades": 0,
        "realized_pnl": None,
        "status": "NOT_VERIFIED",
        "deployment_status": "PAPER",
        "source": "BOT_ATTESTED",
        "instrument_scope": ["NEARUSDT", "AAVEUSDT"],
        "direction_scope": ["LONG", "SHORT"],
    }
    value.update(overrides)
    return value


def test_snapshot_contract_keeps_bot_attestation_and_missing_period_explicit():
    result = validate_peir_edge_snapshot(snapshot())

    assert result.accepted is True
    assert result.validation_status == "INSUFFICIENT_EVIDENCE"
    assert result.provenance_status == "BOT_ATTESTED"
    assert "measurement period is incomplete" in result.warnings
    assert "performance values are bot-attested, not independently verified" in result.warnings
    assert result.normalized["measured_at"] == "2027-01-01T10:00:00+00:00"
    assert len(result.raw_hash) == 64


@pytest.mark.parametrize(
    "overrides",
    [
        {"contract_version": "edge-performance.v999"},
        {"instrument_scope": ["BTCUSDT"]},
        {"direction_scope": ["SIDEWAYS"]},
    ],
)
def test_snapshot_contract_rejects_unsupported_versions_and_scopes(overrides):
    result = validate_peir_edge_snapshot(snapshot(**overrides))

    assert result.accepted is False
    assert result.validation_status == "INVALID"
    assert result.errors


@pytest.mark.parametrize(
    "overrides",
    [
        {"source_bot": "JACKAL"},
        {"snapshot_id": "x" * 129},
        {"measured_at": "2027-01-01T10:00:00"},
        {"closed_trades": 14},
    ],
)
def test_snapshot_contract_rejects_attribution_and_structure_errors(overrides):
    result = validate_peir_edge_snapshot(snapshot(**overrides))

    assert result.accepted is False
    assert result.validation_status == "INVALID"
    assert result.errors


def test_snapshot_intake_is_append_only_and_conflict_safe(tmp_path):
    config = EdgeRefinerConfig(
        evidence_db_path=str(tmp_path / "evidence.sqlite3"),
        report_dir=str(tmp_path / "reports"),
    )
    refiner = EdgeRefiner(config)
    try:
        first = refiner.ingest_peir_snapshots(
            [snapshot()], dataset_id="peir-2027-01-01", source_cursor="row:1"
        )
        duplicate = refiner.ingest_peir_snapshots(
            [snapshot()], dataset_id="peir-2027-01-01", source_cursor="row:1"
        )
        conflict = refiner.ingest_peir_snapshots(
            [snapshot(sample_count=14)], dataset_id="peir-2027-01-01", source_cursor="row:1"
        )

        assert first == {"ACCEPTED": 1}
        assert duplicate == {"DUPLICATE": 1}
        assert conflict == {"CONFLICT": 1}
        assert refiner.store.db.execute("SELECT COUNT(*) FROM peir_snapshots").fetchone()[0] == 1
        stored = refiner.store.db.execute(
            "SELECT normalized_json FROM peir_snapshots"
        ).fetchone()
        assert json.loads(stored[0])["sample_count"] == 13
        actions = [row[0] for row in refiner.store.db.execute(
            "SELECT action FROM audit_log ORDER BY id"
        ).fetchall()]
        assert actions == ["PEIR_SNAPSHOT_ACCEPT", "PEIR_SNAPSHOT_DUPLICATE", "PEIR_SNAPSHOT_CONFLICT"]
        summary = refiner.store.peir_snapshot_summary()
        assert summary["total"] == 1
        assert summary["unique_snapshot_ids"] == 1
        assert summary["duplicate_count"] == 1
        assert summary["conflict_count"] == 1
    finally:
        refiner.store.close()


def test_snapshot_report_exposes_intake_summary(tmp_path):
    config = EdgeRefinerConfig(
        evidence_db_path=str(tmp_path / "evidence.sqlite3"),
        report_dir=str(tmp_path / "reports"),
    )
    refiner = EdgeRefiner(config)
    try:
        refiner.ingest_peir_snapshots([snapshot()], dataset_id="peir-fixture")
        report = refiner.report()
        assert report["peir_snapshot_intake"]["total"] == 1
        assert report["peir_snapshot_intake"]["unique_snapshot_ids"] == 1
        assert json.dumps(report["peir_snapshot_intake"])
    finally:
        refiner.store.close()


def test_jsonl_export_is_bounded_and_records_source_cursors(tmp_path):
    export = tmp_path / "peir-export.jsonl"
    export.write_text(
        json.dumps(snapshot(snapshot_id="kings:edge:1"))
        + "\n"
        + json.dumps(snapshot(snapshot_id="kings:edge:2"))
        + "\n",
        encoding="utf-8",
    )
    config = EdgeRefinerConfig(
        evidence_db_path=str(tmp_path / "evidence.sqlite3"),
        report_dir=str(tmp_path / "reports"),
    )
    refiner = EdgeRefiner(config)
    try:
        result = refiner.ingest_peir_export(export, dataset_id="export-fixture")
        assert result["RECORDS"] == 2
        assert result["ACCEPTED"] == 2
        assert len(result["source_hash"]) == 64
        cursors = [row[0] for row in refiner.store.db.execute(
            "SELECT source_cursor FROM peir_snapshots ORDER BY id"
        ).fetchall()]
        assert cursors == ["export-row:0", "export-row:1"]
    finally:
        refiner.store.close()


def test_export_rejects_oversized_input(tmp_path):
    export = tmp_path / "large.json"
    export.write_text("{}", encoding="utf-8")
    config = EdgeRefinerConfig(
        evidence_db_path=str(tmp_path / "evidence.sqlite3"),
        report_dir=str(tmp_path / "reports"),
    )
    refiner = EdgeRefiner(config)
    try:
        with pytest.raises(ValueError, match="exceeds"):
            refiner.ingest_peir_export(export, max_bytes=1)
    finally:
        refiner.store.close()


def test_retention_prunes_local_evidence_without_touching_input(tmp_path):
    config = EdgeRefinerConfig(
        evidence_db_path=str(tmp_path / "evidence.sqlite3"),
        report_dir=str(tmp_path / "reports"),
        run_retention_days=30,
    )
    refiner = EdgeRefiner(config)
    try:
        refiner.ingest_records(
            [{"event_type": "GENERATED", "symbol": "NEARUSDT", "side": "LONG"}],
            dataset_id="retention-fixture",
        )
        refiner.ingest_peir_snapshots([snapshot()], dataset_id="retention-fixture")
        refiner.store.db.execute(
            "UPDATE evidence_events SET created_at='2000-01-01T00:00:00+00:00'"
        )
        refiner.store.db.execute(
            "UPDATE peir_snapshots SET ingested_at='2000-01-01T00:00:00+00:00'"
        )
        refiner.store.db.execute(
            "UPDATE audit_log SET created_at='2000-01-01T00:00:00+00:00'"
        )
        refiner.store.db.commit()

        deleted = refiner.store.prune_retention(30)

        assert deleted["evidence_events"] == 1
        assert deleted["peir_snapshots"] == 1
        assert refiner.store.db.execute("SELECT COUNT(*) FROM evidence_events").fetchone()[0] == 0
        assert refiner.store.db.execute("SELECT COUNT(*) FROM peir_snapshots").fetchone()[0] == 0
    finally:
        refiner.store.close()
