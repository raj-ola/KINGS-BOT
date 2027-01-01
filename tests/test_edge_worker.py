import json

from kings.edge_refiner import EdgeRefiner, EdgeRefinerConfig
from kings.edge_worker import EdgeRefinerWorker
from kings.storage import Store


def _worker(tmp_path, source_db):
    config = EdgeRefinerConfig(
        source_db_path=str(source_db),
        evidence_db_path=str(tmp_path / "edge" / "evidence.sqlite3"),
        report_dir=str(tmp_path / "edge" / "reports"),
        min_sample_size=2,
        interval_seconds=30,
        run_timeout_seconds=5,
    )
    return EdgeRefinerWorker(config=config, refiner=EdgeRefiner(config))


def test_worker_runs_read_only_collection_and_persists_health(tmp_path):
    source = tmp_path / "kings.sqlite3"
    source.write_bytes(b"not sqlite")
    worker = _worker(tmp_path, source)
    try:
        result = worker.run_once()
        assert result["status"] == "FAILED"
        assert result["error_type"] in {"DatabaseError", "OperationalError"}
        assert worker.health()["ready"] is False
    finally:
        worker.close()


def test_worker_success_writes_latest_report_and_run_ledger(tmp_path):
    source = tmp_path / "kings.sqlite3"
    source_store = Store(source)
    source_store.close()
    worker = _worker(tmp_path, source)
    try:
        result = worker.run_once()
        assert result["status"] == "OK"
        report_path = tmp_path / "edge" / "reports" / "edge-refiner-latest.json"
        assert report_path.exists()
        assert json.loads(report_path.read_text())['observation_only'] is True
        assert worker.health()["ready"] is True
        assert worker.refiner.store.latest_run()["status"] == "OK"
    finally:
        worker.close()


def test_worker_restart_reuses_evidence_without_duplicate_events(tmp_path):
    source = tmp_path / "kings.sqlite3"
    source_store = Store(source)
    source_store.close()

    first = _worker(tmp_path, source)
    try:
        assert first.run_once()["status"] == "OK"
    finally:
        first.close()

    second = _worker(tmp_path, source)
    try:
        assert second.run_once()["status"] == "OK"
        assert second.refiner.store.latest_run()["status"] == "OK"
        assert second.refiner.store.db.execute("SELECT COUNT(*) FROM refiner_runs").fetchone()[0] == 2
        assert second.refiner.store.db.execute("SELECT COUNT(*) FROM evidence_events").fetchone()[0] == 0
    finally:
        second.close()


def test_worker_does_not_overlap(tmp_path):
    source = tmp_path / "kings.sqlite3"
    source.touch()
    worker = _worker(tmp_path, source)
    worker._run_lock.acquire()
    try:
        assert worker.run_once()["status"] == "SKIPPED_OVERLAP"
    finally:
        worker._run_lock.release()
        worker.close()
