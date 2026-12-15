import asyncio

import httpx

import kings.notifications as notifications


class FakeResponse:
    def __init__(self, payload, status=200):
        self.payload = payload
        self.status = status

    def raise_for_status(self):
        if self.status >= 400:
            request = httpx.Request("POST", "https://api.telegram.org/test")
            response = httpx.Response(self.status, request=request)
            raise httpx.HTTPStatusError("bad status", request=request, response=response)

    def json(self):
        return self.payload


class FakeAsyncClient:
    response = FakeResponse({"ok": True})

    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def post(self, *args, **kwargs):
        return self.response


def test_telegram_notify_returns_false_when_not_configured(monkeypatch):
    monkeypatch.setattr(notifications.settings, "telegram_bot_token", "")
    monkeypatch.setattr(notifications.settings, "telegram_chat_id", "")
    assert asyncio.run(notifications.notify("test")) is False


def test_telegram_notify_requires_api_ok_true(monkeypatch):
    monkeypatch.setattr(notifications.settings, "telegram_bot_token", "test-token")
    monkeypatch.setattr(notifications.settings, "telegram_chat_id", "test-chat")
    monkeypatch.setattr(notifications.httpx, "AsyncClient", FakeAsyncClient)
    FakeAsyncClient.response = FakeResponse({"ok": False, "description": "rejected"})
    assert asyncio.run(notifications.notify("test")) is False


def test_telegram_notify_reports_success_only_after_api_confirmation(monkeypatch):
    monkeypatch.setattr(notifications.settings, "telegram_bot_token", "test-token")
    monkeypatch.setattr(notifications.settings, "telegram_chat_id", "test-chat")
    monkeypatch.setattr(notifications.httpx, "AsyncClient", FakeAsyncClient)
    FakeAsyncClient.response = FakeResponse({"ok": True, "result": {"message_id": 1}})
    assert asyncio.run(notifications.notify("test")) is True


def test_telegram_notify_catches_http_failures(monkeypatch):
    monkeypatch.setattr(notifications.settings, "telegram_bot_token", "test-token")
    monkeypatch.setattr(notifications.settings, "telegram_chat_id", "test-chat")
    monkeypatch.setattr(notifications.httpx, "AsyncClient", FakeAsyncClient)
    FakeAsyncClient.response = FakeResponse({"ok": False}, status=503)
    assert asyncio.run(notifications.notify("test")) is False
