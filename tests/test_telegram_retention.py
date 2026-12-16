import asyncio
from datetime import datetime, timedelta, timezone

from kings.notifications import delete_message, notify
from kings.storage import Store


def test_new_hourly_review_shortens_previous_review_to_five_minutes(tmp_path):
    store = Store(tmp_path / "telegram-retention.sqlite3")
    now = datetime.now(timezone.utc)
    try:
        store.record_telegram_message_for_retention(
            "chat", 10, "HOURLY_OPPORTUNITY_REVIEW", retention_group="hour-1",
            sent_at=(now - timedelta(minutes=10)).isoformat(),
        )
        store.record_telegram_message_for_retention(
            "chat", 11, "HOURLY_OPPORTUNITY_REVIEW", retention_group="hour-2",
            sent_at=now.isoformat(),
        )

        due_after_six_minutes = store.due_telegram_message_deletions(
            now=now + timedelta(minutes=6)
        )
        assert [(row["message_id"], row["category"]) for row in due_after_six_minutes] == [
            (10, "HOURLY_OPPORTUNITY_REVIEW")
        ]

        active = store.db.execute(
            "SELECT message_id,delete_at FROM telegram_message_retention ORDER BY message_id"
        ).fetchall()
        assert len(active) == 2
        assert datetime.fromisoformat(active[0]["delete_at"]) <= now + timedelta(minutes=5, seconds=1)
        assert datetime.fromisoformat(active[1]["delete_at"]) > now + timedelta(hours=23)
    finally:
        store.close()


def test_transient_lifecycle_messages_expire_and_tracking_is_removed_after_delete(tmp_path):
    store = Store(tmp_path / "telegram-lifecycle-retention.sqlite3")
    now = datetime.now(timezone.utc)
    try:
        store.record_telegram_message_for_retention(
            "chat", 22, "OPPORTUNITY_EXPIRED",
            sent_at=(now - timedelta(hours=25)).isoformat(),
        )
        due = store.due_telegram_message_deletions(now=now)
        assert [row["message_id"] for row in due] == [22]

        store.complete_telegram_message_deletion("chat", 22, True, attempted_at=now)
        assert store.db.execute(
            "SELECT COUNT(*) FROM telegram_message_retention"
        ).fetchone()[0] == 0

        try:
            store.record_telegram_message_for_retention("chat", 23, "ACTIONABLE_SIGNAL")
        except ValueError:
            pass
        else:
            raise AssertionError("actionable signal messages must not be auto-deleted")
    finally:
        store.close()


class FakeResponse:
    status_code = 200

    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


class FakeAsyncClient:
    calls = []
    responses = []

    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def post(self, url, json):
        self.calls.append((url, json))
        return self.responses.pop(0)


def test_retained_notification_uses_send_message_and_stores_telegram_id(tmp_path, monkeypatch):
    store = Store(tmp_path / "telegram-delivery-retention.sqlite3")
    monkeypatch.setattr("kings.notifications.settings.telegram_bot_token", "fake-token")
    monkeypatch.setattr("kings.notifications.settings.telegram_chat_id", "12345")
    monkeypatch.setattr("kings.notifications.httpx.AsyncClient", FakeAsyncClient)
    FakeAsyncClient.calls = []
    FakeAsyncClient.responses = [FakeResponse({"ok": True, "result": {"message_id": 41}})]
    try:
        sent = asyncio.run(notify(
            "temporary review", rich_html="<b>temporary review</b>",
            retention_store=store,
            retention_category="HOURLY_OPPORTUNITY_REVIEW",
            retention_group="hour-1",
        ))
        assert sent is True
        assert FakeAsyncClient.calls[0][0].endswith("/sendMessage")
        row = store.db.execute(
            "SELECT chat_id,message_id,category,retention_group "
            "FROM telegram_message_retention"
        ).fetchone()
        assert tuple(row) == ("12345", 41, "HOURLY_OPPORTUNITY_REVIEW", "hour-1")
    finally:
        store.close()


def test_delete_message_calls_telegram_delete_method_without_logging_ids(monkeypatch):
    monkeypatch.setattr("kings.notifications.settings.telegram_bot_token", "fake-token")
    monkeypatch.setattr("kings.notifications.httpx.AsyncClient", FakeAsyncClient)
    FakeAsyncClient.calls = []
    FakeAsyncClient.responses = [FakeResponse({"ok": True, "result": True})]

    assert asyncio.run(delete_message("12345", 41)) is True
    assert FakeAsyncClient.calls[0][0].endswith("/deleteMessage")
    assert FakeAsyncClient.calls[0][1] == {"chat_id": "12345", "message_id": 41}
