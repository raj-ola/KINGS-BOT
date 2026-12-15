import asyncio
import json

from kings.storage import Store
import kings.telegram_ui as telegram_ui
from kings.telegram_ui import dashboard_content, dashboard_text, handle_update


def test_performance_view_uses_resolved_denominator_and_trade_accounting(tmp_path):
    store = Store(tmp_path / "telegram.sqlite3")
    try:
        trade = store.add_trade({
            "symbol": "AAVEUSDT", "side": "SHORT", "entry_price": 100,
            "quantity": 2, "stop_price": 110, "targets": [90],
        })
        store.event(trade, "TP1_CONFIRMED", price=90)
        performance = dashboard_text("performance", store)
        history = dashboard_text("history", store)
        assert "Win rate: <b>1/1 · 100.0%</b>" in performance
        assert "Loss rate: <b>0/1 · 0.0%</b> (SL 0; BE 0)" in performance
        assert "Confirmed trades: 1 · Open: 0 · Closed: 1" in performance
        assert "Realized gross P&amp;L: <b>20</b>" in performance
        assert "Net P&amp;L: unavailable" in performance
        assert "AAVEUSDT SHORT" in history
        assert "WIN" in history
    finally:
        store.close()


def test_zero_record_performance_does_not_invent_rates(tmp_path):
    store = Store(tmp_path / "empty-telegram.sqlite3")
    try:
        text = dashboard_text("performance", store)
        assert "No resolved outcomes yet (sample: 0)." in text
        assert "Win rate:" not in text
        assert "Loss rate:" not in text
    finally:
        store.close()


def test_dashboard_offers_all_requested_views(tmp_path):
    store = Store(tmp_path / "dashboard-views.sqlite3")
    try:
        _, rich = dashboard_content("main", store)
        for section in ("main", "open", "active", "history", "performance", "engines", "signals"):
            assert f'data="dash:{section}"' in rich
    finally:
        store.close()


def test_dashboard_callback_is_scoped_to_configured_chat(tmp_path, monkeypatch):
    store = Store(tmp_path / "callback-auth.sqlite3")
    monkeypatch.setattr(telegram_ui.settings, "telegram_bot_token", "test-token")
    monkeypatch.setattr(telegram_ui.settings, "telegram_chat_id", "12345")
    answers = []

    async def fake_answer(callback_id, **kwargs):
        answers.append((callback_id, kwargs))
        return True

    monkeypatch.setattr(telegram_ui, "answer_callback", fake_answer)
    try:
        result = asyncio.run(handle_update({
            "callback_query": {
                "id": "callback-1", "data": "dash:performance",
                "message": {"chat": {"id": 99999}, "message_id": 7},
            },
        }, store))
        assert result["ok"] is False
        assert "chat" in result["reason"].lower()
        assert answers[0][0] == "callback-1"
    finally:
        store.close()


def test_callback_edits_existing_dashboard_and_validates_section(tmp_path, monkeypatch):
    store = Store(tmp_path / "callback-edit.sqlite3")
    monkeypatch.setattr(telegram_ui.settings, "telegram_bot_token", "test-token")
    monkeypatch.setattr(telegram_ui.settings, "telegram_chat_id", "12345")
    edited = []

    async def fake_answer(callback_id, **kwargs):
        return True

    async def fake_edit(chat_id, message_id, text, **kwargs):
        edited.append((chat_id, message_id, text, kwargs))
        return True

    monkeypatch.setattr(telegram_ui, "answer_callback", fake_answer)
    monkeypatch.setattr(telegram_ui, "edit_message", fake_edit)
    try:
        result = asyncio.run(handle_update({
            "callback_query": {
                "id": "callback-2", "data": "dash:performance",
                "message": {"chat": {"id": 12345}, "message_id": 88},
            },
        }, store))
        assert result == {"ok": True, "section": "performance"}
        assert edited[0][0:2] == (12345, 88)
        assert "No resolved outcomes yet" in edited[0][2]

        rejected = asyncio.run(handle_update({
            "callback_query": {
                "id": "callback-3", "data": "dash:unexpected",
                "message": {"chat": {"id": 12345}, "message_id": 88},
            },
        }, store))
        assert rejected["ok"] is False
        assert len(edited) == 1
    finally:
        store.close()


def test_start_command_sends_main_dashboard_to_authorized_chat(tmp_path, monkeypatch):
    store = Store(tmp_path / "start-dashboard.sqlite3")
    monkeypatch.setattr(telegram_ui.settings, "telegram_bot_token", "test-token")
    monkeypatch.setattr(telegram_ui.settings, "telegram_chat_id", "12345")
    sent = []

    async def fake_send(plain, rich):
        sent.append((plain, rich))
        return True

    monkeypatch.setattr(telegram_ui, "send_dashboard", fake_send)
    try:
        result = asyncio.run(handle_update({
            "message": {
                "text": "/dashboard", "chat": {"id": 12345, "type": "private"},
                "from": {"id": 12345},
            },
        }, store))
        assert result == {"ok": True, "section": "main"}
        assert "MAIN DASHBOARD" in sent[0][0]
        assert "MAIN DASHBOARD" in sent[0][1]
    finally:
        store.close()
