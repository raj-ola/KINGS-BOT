import json
import threading

from kings.edge_refiner import EdgeRefiner, EdgeRefinerConfig
from kings.edge_worker import EdgeRefinerWorker


def _snapshot(snapshot_id="kings:edge:2027-01-01T10:00:00+00:00"):
    return {
        "contract_version": "edge-performance.v1",
        "source_bot": "KINGS",
        "snapshot_id": snapshot_id,
        "edge_id": "kings-edge",
        "edge_version": "kings-edge.v1",
        "strategy_ref": "KINGS",
        "measured_at": "2027-01-01T10:00:00+00:00",
        "sample_count": 1,
        "closed_trades": 0,
        "status": "NOT_VERIFIED",
        "deployment_status": "PAPER",
        "source": "BOT_ATTESTED",
        "instrument_scope": ["NEARUSDT", "AAVEUSDT"],
        "direction_scope": ["LONG", "SHORT"],
    }


def _worker(tmp_path, export_path):
    config = EdgeRefinerConfig(
        peir_export_path=str(export_path),
        evidence_db_path=str(tmp_path / "edge" / "evidence.sqlite3"),
        report_dir=str(tmp_path / "edge" / "reports"),
        min_sample_size=2,
        interval_seconds=300,
        run_timeout_seconds=5,
    )
    return EdgeRefinerWorker(config=config, refiner=EdgeRefiner(config))


def test_worker_runs_read_only_collection_and_persists_health(tmp_path):
    export = tmp_path / "missing.jsonl"
    worker = _worker(tmp_path, export)
    try:
        result = worker.run_once()
        assert result["status"] == "FAILED"
        assert result["error_type"] == "FileNotFoundError"
        assert worker.health()["ready"] is False
        assert worker.health()["source_kind"] == "PEIR_READ_ONLY_JSON_EXPORT"
        assert worker.health()["no_peir_writes"] is True
    finally:
        worker.close()


def test_worker_success_writes_latest_report_and_run_ledger(tmp_path):
    export = tmp_path / "peir-export.jsonl"
    export.write_text(json.dumps(_snapshot()) + "\n", encoding="utf-8")
    worker = _worker(tmp_path, export)
    try:
        result = worker.run_once()
        assert result["status"] == "OK"
        assert result["source_kind"] == "PEIR_READ_ONLY_JSON_EXPORT"
        assert result["ingested"]["RECORDS"] == 1
        report_path = tmp_path / "edge" / "reports" / "edge-refiner-latest.json"
        assert report_path.exists()
        assert json.loads(report_path.read_text())['observation_only'] is True
        assert json.loads(report_path.read_text())['collection_mode'] == "PEIR_READ_ONLY_JSON_EXPORT"
        assert worker.health()["ready"] is True
        assert worker.refiner.store.latest_run()["status"] == "OK"
    finally:
        worker.close()


def test_worker_restart_reuses_evidence_without_duplicate_events(tmp_path):
    export = tmp_path / "peir-export.jsonl"
    export.write_text(json.dumps(_snapshot()) + "\n", encoding="utf-8")

    first = _worker(tmp_path, export)
    try:
        assert first.run_once()["status"] == "OK"
    finally:
        first.close()

    second = _worker(tmp_path, export)
    try:
        assert second.run_once()["status"] == "OK"
        assert second.refiner.store.latest_run()["status"] == "OK"
        assert second.refiner.store.db.execute("SELECT COUNT(*) FROM refiner_runs").fetchone()[0] == 2
        assert second.refiner.store.db.execute("SELECT COUNT(*) FROM peir_snapshots").fetchone()[0] == 1
        assert second.refiner.store.db.execute(
            "SELECT COUNT(*) FROM audit_log WHERE action='PEIR_SNAPSHOT_DUPLICATE'"
        ).fetchone()[0] == 1
    finally:
        second.close()


def test_worker_does_not_overlap(tmp_path):
    export = tmp_path / "peir-export.jsonl"
    export.write_text(json.dumps(_snapshot()) + "\n", encoding="utf-8")
    worker = _worker(tmp_path, export)
    worker._run_lock.acquire()
    try:
        assert worker.run_once()["status"] == "SKIPPED_OVERLAP"
    finally:
        worker._run_lock.release()
        worker.close()


def test_worker_rejects_invalid_export_and_stays_not_ready(tmp_path):
    export = tmp_path / "invalid.jsonl"
    invalid = _snapshot()
    invalid["contract_version"] = "edge-performance.v999"
    export.write_text(json.dumps(invalid) + "\n", encoding="utf-8")
    worker = _worker(tmp_path, export)
    try:
        result = worker.run_once()
        assert result["status"] == "FAILED"
        assert result["error_type"] == "ValueError"
        assert worker.health()["ready"] is False
        assert worker.refiner.store.latest_run()["status"] == "FAILED"
        assert not (tmp_path / "edge" / "reports" / "edge-refiner-latest.json").exists()
    finally:
        worker.close()


def test_worker_cancellation_prevents_success_publication(tmp_path):
    export = tmp_path / "peir-export.jsonl"
    export.write_text(json.dumps(_snapshot()) + "\n", encoding="utf-8")
    worker = _worker(tmp_path, export)
    cancel_event = threading.Event()
    original_ingest = worker.refiner.ingest_peir_export

    def ingest_then_cancel(*args, **kwargs):
        result = original_ingest(*args, **kwargs)
        cancel_event.set()
        return result

    worker.refiner.ingest_peir_export = ingest_then_cancel
    try:
        result = worker.run_once(cancel_event=cancel_event)
        assert result["status"] == "FAILED"
        assert result["error_type"] == "EdgeRunCancelled"
        assert worker.health()["ready"] is False
        assert not (tmp_path / "edge" / "reports" / "edge-refiner-latest.json").exists()
    finally:
        worker.close()
