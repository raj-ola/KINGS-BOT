import logging
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from kings.config import settings


def test_http_transport_logs_do_not_emit_request_urls():
    assert logging.getLogger("httpx").level >= logging.WARNING
    assert logging.getLogger("httpcore").level >= logging.WARNING


# Create an isolated database before importing the application.
_api_test_directory = tempfile.TemporaryDirectory(
    prefix="kings-api-tests-"
)

_original_db_path = settings.kings_db_path
_original_api_token = settings.kings_api_token

settings.kings_db_path = str(
    Path(_api_test_directory.name) / "api-tests.sqlite3"
)
settings.kings_api_token = "kings-api-test-secret"

try:
    from kings.app import app, manager
finally:
    settings.kings_db_path = _original_db_path
    settings.kings_api_token = _original_api_token


TEST_TOKEN = "kings-api-test-secret"


class FakeStore:
    def signal_history(self, signal_id):
        if signal_id == 41:
            return [
                {
                    "event_type": "CREATED",
                    "lifecycle_status": "ACTIVE",
                    "revision": 1,
                },
                {
                    "event_type": "MATERIALLY_UPDATED",
                    "lifecycle_status": "ACTIVE",
                    "revision": 2,
                },
            ]

        return []


@pytest.fixture(scope="module", autouse=True)
def cleanup_test_database():
    yield

    # Close SQLite before Windows attempts to remove its directory.
    try:
        manager.store.db.close()
    finally:
        _api_test_directory.cleanup()


@pytest.fixture
def api_client(monkeypatch):
    monkeypatch.setattr(
        manager,
        "store",
        FakeStore(),
    )

    monkeypatch.setattr(
        settings,
        "kings_api_token",
        TEST_TOKEN,
    )

    # Do not start application lifespan or the scheduler.
    client = TestClient(app)

    yield client

    client.close()


def test_signal_history_returns_revision_history(api_client):
    response = api_client.get(
        "/admin/signals/41/history",
        headers={"X-Kings-Token": TEST_TOKEN},
    )

    assert response.status_code == 200

    body = response.json()

    assert body["signal_id"] == 41
    assert len(body["history"]) == 2
    assert body["history"][0]["revision"] == 1
    assert body["history"][1]["revision"] == 2


def test_signal_history_rejects_missing_token(api_client):
    response = api_client.get(
        "/admin/signals/41/history",
    )

    assert response.status_code == 401


def test_signal_history_rejects_invalid_token(api_client):
    response = api_client.get(
        "/admin/signals/41/history",
        headers={"X-Kings-Token": "wrong-token"},
    )

    assert response.status_code == 401


def test_signal_history_returns_404_for_missing_signal(api_client):
    response = api_client.get(
        "/admin/signals/999/history",
        headers={"X-Kings-Token": TEST_TOKEN},
    )

    assert response.status_code == 404


def test_signal_history_rejects_non_positive_id(api_client):
    response = api_client.get(
        "/admin/signals/0/history",
        headers={"X-Kings-Token": TEST_TOKEN},
    )

    assert response.status_code == 404


def test_admin_api_is_disabled_without_configured_token(
    api_client,
    monkeypatch,
):
    monkeypatch.setattr(
        settings,
        "kings_api_token",
        "",
    )

    response = api_client.get(
        "/admin/signals/41/history",
        headers={"X-Kings-Token": TEST_TOKEN},
    )

    assert response.status_code == 503

def test_live_and_ready_endpoints_are_separate(api_client, monkeypatch):
    monkeypatch.setattr(manager, "last_scan", None)
    monkeypatch.setattr(manager, "last_scan_status", None, raising=False)
    live_response = api_client.get("/live")
    ready_response = api_client.get("/ready")
    assert live_response.status_code == 200
    assert live_response.json()["status"] == "alive"
    assert ready_response.status_code == 503
    assert ready_response.json()["ready"] is False


def test_ready_returns_success_only_after_recent_completed_scan(api_client, monkeypatch):
    from datetime import datetime, timezone
    monkeypatch.setattr(manager, "last_scan", datetime.now(timezone.utc).isoformat())
    monkeypatch.setattr(manager, "last_scan_status", "OK", raising=False)
    response = api_client.get("/ready")
    assert response.status_code == 200
    assert response.json()["ready"] is True


def test_ready_rejects_recent_but_partial_scan(api_client, monkeypatch):
    from datetime import datetime, timezone
    monkeypatch.setattr(manager, "last_scan", datetime.now(timezone.utc).isoformat())
    monkeypatch.setattr(manager, "last_scan_status", "PARTIAL", raising=False)
    response = api_client.get("/ready")
    assert response.status_code == 503
    assert response.json()["ready"] is False
    assert response.json()["last_scan_status"] == "PARTIAL"
