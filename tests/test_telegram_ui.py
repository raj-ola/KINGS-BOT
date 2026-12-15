from kings.storage import Store
import asyncio

import kings.telegram_ui as telegram_ui
from kings.telegram_ui import dashboard_text


def test_dashboard_uses_database_trade_history_and_performance(tmp_path):
    store = Store(tmp_path / "telegram.sqlite3")
    try:
        trade = store.add_trade({
            "symbol": "AAVEUSDT", "side": "SHORT", "entry_price": 100,
            "quantity": 2, "stop_price": 110, "targets": [90],
        })
        store.event(trade, "TP1_CONFIRMED", price=90)
        performance = dashboard_text("performance", store)
        history = dashboard_text("history", store)
        assert "Wins: 1 (100.0%)" in performance
        assert "AAVEUSDT SHORT · CLOSED · WIN · P&L 20.000000" in history
    finally:
        store.close()


def test_dashboard_callback_is_scoped_to_configured_chat(tmp_path, monkeypatch):
    store = Store(tmp_path / "callback-auth.sqlite3")
    monkeypatch.setattr(telegram_ui.settings, "telegram_bot_token", "test-token")
    monkeypatch.setattr(telegram_ui.settings, "telegram_chat_id", "12345")
    try:
        result = asyncio.run(telegram_ui.handle_update({
            "callback_query": {
                "id": "callback-1",
                "data": "dash:performance",
                "message": {"chat": {"id": 99999}},
            },
        }, store))
        assert result["ok"] is False
        assert "chat" in result["reason"].lower()
    finally:
        store.close()


def test_dashboard_callback_sends_database_view_to_authorized_chat(tmp_path, monkeypatch):
    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"ok": True}

    class Client:
        calls = []

        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, json):
            self.calls.append((url, json))
            return Response()

    monkeypatch.setattr(telegram_ui.settings, "telegram_bot_token", "test-token")
    monkeypatch.setattr(telegram_ui.settings, "telegram_chat_id", "12345")
    monkeypatch.setattr(telegram_ui.httpx, "AsyncClient", Client)
    store = Store(tmp_path / "callback-delivery.sqlite3")
    try:
        result = asyncio.run(telegram_ui.handle_update({
            "callback_query": {
                "id": "callback-2",
                "data": "dash:performance",
                "message": {"chat": {"id": 12345}},
            },
        }, store))
        assert result == {"ok": True, "section": "performance"}
        assert Client.calls[1][1]["chat_id"] == 12345
        assert "Confirmed trades: 0" in Client.calls[1][1]["text"]
        assert Client.calls[1][1]["reply_markup"]["inline_keyboard"]
    finally:
        store.close()
