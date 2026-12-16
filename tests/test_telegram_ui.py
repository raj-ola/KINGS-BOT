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
        assert "Loss rate: <b>0/1 · 0.0%</b> (SL 0)" in performance
        assert "Breakeven rate: <b>0/1 · 0.0%</b>" in performance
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
        assert "Win/loss rates unavailable (0 confirmed closed trade outcomes)." in text
        assert "No invalidated or expired opportunities recorded." in text
    finally:
        store.close()


def test_dashboard_offers_all_requested_views(tmp_path):
    store = Store(tmp_path / "dashboard-views.sqlite3")
    try:
        _, rich = dashboard_content("main", store)
        for section in ("main", "open", "active", "history", "performance", "engines", "edge", "signals"):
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
        assert "Win/loss rates unavailable (0 confirmed closed trade outcomes)." in edited[0][2]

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


def command_message(text, *, chat_id=12345, sender_id=12345, chat_type="private"):
    return {"message": {
        "text": text,
        "chat": {"id": chat_id, "type": chat_type},
        "from": {"id": sender_id},
    }}


def seed_actionable_signal(store):
    outcome = store.add_signal({
        "symbol": "AAVEUSDT", "side": "SHORT", "method": "4H_BREAKDOWN_RETEST",
        "entry_low": 86.0, "entry_high": 86.5, "stop": 87.5,
        "targets": [82.0, 80.0, 78.0], "setup_level": 86.25,
        "rationale": "Confirmed pivot breakdown and retest.",
        "grade": "RULE-QUALIFIED", "status": "ACTIONABLE_SIGNAL",
        "source_candle_close": 1770000000000,
    })
    return outcome["signal_id"]


def authorize_telegram_test(monkeypatch, sent):
    monkeypatch.setattr(telegram_ui.settings, "telegram_bot_token", "test-token")
    monkeypatch.setattr(telegram_ui.settings, "telegram_chat_id", "12345")

    async def fake_notify(message, *args, **kwargs):
        sent.append(message)
        return True

    monkeypatch.setattr(telegram_ui, "notify", fake_notify)


def test_take_command_records_actual_fill_and_links_signal(tmp_path, monkeypatch):
    store = Store(tmp_path / "telegram-take.sqlite3")
    sent = []
    authorize_telegram_test(monkeypatch, sent)
    try:
        signal_id = seed_actionable_signal(store)
        result = asyncio.run(handle_update(
            command_message(f"/take {signal_id} 86.30 0.42"), store
        ))
        trade = store.trades(open_only=True)[0]
        assert result["ok"] is True
        assert result["trade_id"] == trade["id"]
        assert trade["source_signal_id"] == signal_id
        assert trade["entry_price"] == 86.3
        assert trade["quantity"] == 0.42
        assert trade["stop_price"] == 87.5
        assert "USER-CONFIRMED ACTIVATION" in sent[0]
    finally:
        store.close()


def test_take_command_is_idempotently_guarded_against_open_duplicate(tmp_path, monkeypatch):
    store = Store(tmp_path / "telegram-take-duplicate.sqlite3")
    sent = []
    authorize_telegram_test(monkeypatch, sent)
    try:
        signal_id = seed_actionable_signal(store)
        first = asyncio.run(handle_update(
            command_message(f"/take {signal_id} 86.30 0.42"), store
        ))
        second = asyncio.run(handle_update(
            command_message(f"/take {signal_id} 86.31 0.42"), store
        ))
        assert first["ok"] is True and second["ok"] is True
        assert len(store.trades(open_only=True)) == 1
        assert "already has open trade" in sent[-1]
    finally:
        store.close()


def test_event_command_records_partial_exit_price_and_quantity(tmp_path, monkeypatch):
    store = Store(tmp_path / "telegram-event.sqlite3")
    sent = []
    authorize_telegram_test(monkeypatch, sent)
    try:
        trade_id = store.add_trade({
            "symbol": "AAVEUSDT", "side": "SHORT", "entry_price": 100,
            "quantity": 2, "stop_price": 110, "targets": [90, 80, 70],
        })
        result = asyncio.run(handle_update(
            command_message(f"/event {trade_id} TP1_PARTIAL_CONFIRMED 90 0.5"), store
        ))
        trade = store.trades(open_only=True)[0]
        event = store.trade_events(trade_id)[-1]
        assert result == {"ok": True, "trade_id": trade_id, "event_id": event["id"]}
        assert event["event_type"] == "TP1_PARTIAL_CONFIRMED"
        assert event["price"] == 90
        assert event["quantity"] == 0.5
        assert trade["remaining_quantity"] == 1.5
        assert "CONFIRMED TRADE UPDATE" in sent[0]
    finally:
        store.close()


def test_trade_commands_require_configured_private_chat(tmp_path, monkeypatch):
    store = Store(tmp_path / "telegram-command-auth.sqlite3")
    sent = []
    authorize_telegram_test(monkeypatch, sent)
    try:
        signal_id = seed_actionable_signal(store)
        result = asyncio.run(handle_update(command_message(
            f"/take {signal_id} 86.30 0.42", chat_id=-12345,
            sender_id=555, chat_type="group",
        ), store))
        assert result["ok"] is False
        assert store.trades() == []
        assert sent == []
    finally:
        store.close()


def test_raw_text_is_ignored_and_help_lists_short_commands(tmp_path, monkeypatch):
    store = Store(tmp_path / "telegram-command-help.sqlite3")
    sent = []
    authorize_telegram_test(monkeypatch, sent)
    try:
        ignored = asyncio.run(handle_update(
            command_message("I entered AAVE and it hit TP1"), store
        ))
        help_result = asyncio.run(handle_update(command_message("/help"), store))
        assert ignored == {"ok": True, "ignored": True}
        assert help_result["command_reply"] is True
        assert "/take <signal_id> <actual_fill_price> <filled_quantity>" in sent[0]
        assert "/event <trade_id> <event_type> <actual_price> [quantity]" in sent[0]
        assert "/monthly YYYY-MM" in sent[0]
    finally:
        store.close()


def test_monthly_command_sends_copyable_review_to_authorized_private_chat(tmp_path, monkeypatch):
    store = Store(tmp_path / "monthly-command.sqlite3")
    sent = []
    authorize_telegram_test(monkeypatch, sent)
    try:
        result = asyncio.run(handle_update(
            command_message("/monthly 2026-12"), store
        ))
        assert result == {"ok": True, "command_reply": True}
        assert len(sent) == 1
        assert sent[0].startswith("KINGS MONTHLY STRATEGY REVIEW · 2026-12")
        assert "Sample: 0 · Wins: 0 · Losses: 0 · Breakeven: 0" in sent[0]
        assert "strategy rules automatically" in sent[0]
    finally:
        store.close()
