import asyncio
from copy import deepcopy

import kings.notifications as notifications


class FakeResponse:
    def __init__(self, payload, status=200):
        self.payload = payload
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            import httpx
            request = httpx.Request("POST", "https://api.telegram.org/test")
            response = httpx.Response(self.status_code, request=request)
            raise httpx.HTTPStatusError("bad status", request=request, response=response)

    def json(self):
        return self.payload


class FakeAsyncClient:
    responses = []
    calls = []

    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def post(self, url, json):
        # Capture the request as it was sent; production retries may build a
        # fresh fallback payload after this call.
        self.calls.append((url, deepcopy(json)))
        return self.responses.pop(0)


def prepare(monkeypatch, responses):
    monkeypatch.setattr(notifications.settings, "telegram_bot_token", "fake-secret-token")
    monkeypatch.setattr(notifications.settings, "telegram_chat_id", "12345")
    monkeypatch.setattr(notifications.httpx, "AsyncClient", FakeAsyncClient)
    FakeAsyncClient.responses = list(responses)
    FakeAsyncClient.calls = []


def test_telegram_notify_returns_false_when_not_configured(monkeypatch):
    monkeypatch.setattr(notifications.settings, "telegram_bot_token", "")
    monkeypatch.setattr(notifications.settings, "telegram_chat_id", "")
    assert asyncio.run(notifications.notify("test")) is False


def test_rich_message_delivery_uses_supported_method(monkeypatch):
    prepare(monkeypatch, [FakeResponse({"ok": True, "result": {"message_id": 5}})])
    sent = asyncio.run(notifications.notify(
        "<b>fallback</b>", rich_html="<h2>rich</h2>", parse_mode="HTML",
    ))
    assert sent is True
    assert FakeAsyncClient.calls[0][0].endswith("/sendRichMessage")
    assert FakeAsyncClient.calls[0][1]["rich_message"] == {"html": "<h2>rich</h2>"}


def test_rich_message_unavailable_falls_back_to_html_send_message(monkeypatch):
    prepare(monkeypatch, [
        FakeResponse({"ok": False, "error_code": 404, "description": "Not Found"}, status=404),
        FakeResponse({"ok": True, "result": {"message_id": 6}}),
    ])
    markup = {"inline_keyboard": [[{"text": "Dashboard", "callback_data": "dash:main"}]]}
    sent = asyncio.run(notifications.notify(
        "<b>fallback</b>", reply_markup=markup, rich_html="<h2>rich</h2>", parse_mode="HTML",
    ))
    assert sent is True
    assert [call[0].rsplit("/", 1)[-1] for call in FakeAsyncClient.calls] == [
        "sendRichMessage", "sendMessage",
    ]
    assert FakeAsyncClient.calls[1][1]["text"] == "<b>fallback</b>"
    assert FakeAsyncClient.calls[1][1]["parse_mode"] == "HTML"
    assert FakeAsyncClient.calls[1][1]["reply_markup"] == markup


def test_rich_validation_failure_does_not_fallback_or_duplicate(monkeypatch):
    prepare(monkeypatch, [FakeResponse({
        "ok": False, "error_code": 400, "description": "Can't parse rich message",
    }, status=400)])
    assert asyncio.run(notifications.notify(
        "fallback", rich_html="<invalid>", parse_mode="HTML",
    )) is False
    assert len(FakeAsyncClient.calls) == 1


def test_legacy_delivery_failure_returns_false(monkeypatch):
    prepare(monkeypatch, [FakeResponse({"ok": False}, status=503)])
    assert asyncio.run(notifications.notify("test")) is False


def test_unsupported_button_style_retries_without_style(monkeypatch):
    prepare(monkeypatch, [
        FakeResponse({"ok": False, "error_code": 400, "description": "Unsupported field: style"}, status=400),
        FakeResponse({"ok": True}),
    ])
    markup = {"inline_keyboard": [[{
        "text": "Dashboard", "callback_data": "dash:main", "style": "primary",
    }]]}
    assert asyncio.run(notifications.notify("text", reply_markup=markup)) is True
    assert FakeAsyncClient.calls[0][1]["reply_markup"]["inline_keyboard"][0][0]["style"] == "primary"
    assert "style" not in FakeAsyncClient.calls[1][1]["reply_markup"]["inline_keyboard"][0][0]


def test_telegram_failure_logs_no_token_or_chat_id(monkeypatch, caplog):
    prepare(monkeypatch, [FakeResponse({"ok": False}, status=503)])
    asyncio.run(notifications.notify("test"))
    assert "fake-secret-token" not in caplog.text
    assert "12345" not in caplog.text
