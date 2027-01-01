import time

from fastapi.testclient import TestClient


def test_edge_service_exposes_liveness_and_degraded_readiness(tmp_path, monkeypatch):
    monkeypatch.setenv("KINGS_EDGE_SOURCE_DB", str(tmp_path / "missing.sqlite3"))
    monkeypatch.setenv("KINGS_EDGE_EVIDENCE_DB", str(tmp_path / "edge" / "evidence.sqlite3"))
    monkeypatch.setenv("KINGS_EDGE_REPORT_DIR", str(tmp_path / "edge" / "reports"))
    monkeypatch.setenv("KINGS_EDGE_INTERVAL_SECONDS", "30")
    monkeypatch.setenv("KINGS_EDGE_RUN_TIMEOUT_SECONDS", "5")

    from kings.edge_service import app

    with TestClient(app) as client:
        live = client.get("/live")
        assert live.status_code == 200
        assert live.json()["observation_only"] is True

        ready = None
        for _ in range(20):
            ready = client.get("/ready")
            if ready.json()["consecutive_failures"] >= 1:
                break
            time.sleep(0.05)
        assert ready is not None
        assert ready.status_code == 503
        assert ready.json()["consecutive_failures"] >= 1

        report = client.get("/report")
        assert report.status_code == 404
