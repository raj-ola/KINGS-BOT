from datetime import datetime, timezone

import pytest

from kings.manager import KingsManager
from kings.storage import Store
from kings.telegram_formatting import hourly_opportunity_review_message, lifecycle_message


def test_hourly_review_distinguishes_wait_touch_and_watching_states():
    message, rich = hourly_opportunity_review_message(
        "2026-12-16 06:00 WAT",
        "OK",
        [
            {
                "id": 22, "symbol": "NEARUSDT", "side": "LONG",
                "revision": 2, "generation": 1, "lifecycle_status": "ACTIVE",
                "price": 2.30, "entry_low": 2.21, "entry_high": 2.24,
                "stop": 2.17, "tp1": 2.55,
                "price_state": "2.68% beyond zone; entry not reached",
                "entry_state": "Entry has not been reached. Wait; do not chase.",
            },
            {
                "id": 21, "symbol": "AAVEUSDT", "side": "LONG",
                "revision": 1, "generation": 1, "lifecycle_status": "WATCHING",
                "price": 84.69, "entry_low": 84.5, "entry_high": 85.0,
                "stop": 82.0, "tp1": 88.0,
                "price_state": "inside entry zone",
                "entry_state": "ENTRY ZONE TOUCHED. Check your exchange.",
            },
        ],
    )

    assert "KINGS · HOURLY OPPORTUNITY REVIEW" in message
    assert "Wait; do not chase" in message
    assert "not currently requalified" in message
    assert "KINGS cannot see exchange orders" in message
    assert "<tg-button-row>" in rich


def test_terminal_signal_notice_tells_user_to_cancel_pending_limit():
    message, _ = lifecycle_message({
        "event_type": "INVALIDATED", "symbol": "NEARUSDT", "side": "LONG",
        "signal_id": 22, "lifecycle_status": "INVALIDATED", "price": 2.17,
    })
    assert "cancel it manually" in message
    assert "KINGS cannot view or change exchange orders" in message


def test_failed_scan_review_does_not_claim_there_are_no_active_signals():
    message, _ = hourly_opportunity_review_message(
        "2026-12-16 06:00 WAT", "PARTIAL", []
    )
    assert "Fresh market data was unavailable" in message
    assert "Do not place or rely on a pending order using stale prices" in message
    assert "No active signal opportunities" not in message


@pytest.mark.asyncio
async def test_hourly_review_is_persistently_deduplicated_and_uses_latest_price(
    tmp_path, monkeypatch,
):
    store = Store(tmp_path / "hourly-review.sqlite3")
    sent = []

    async def fake_notify(message, **kwargs):
        sent.append(message)
        return True

    monkeypatch.setattr("kings.manager.notify", fake_notify)
    store.add_signal({
        "symbol": "NEARUSDT", "side": "LONG", "method": "4H_DEMAND_FIRST_TOUCH",
        "entry_low": 2.21, "entry_high": 2.24, "stop": 2.17,
        "targets": [2.55, 2.61, 2.67], "structural_invalidation": 2.17,
        "rationale": "test", "grade": "RULE-QUALIFIED", "rr_to_tp1": 2.0,
        "created_at": "2026-12-16T04:00:00+00:00", "source_candle_close": 1,
        "setup_level": 2.228,
    })
    manager = KingsManager.__new__(KingsManager)
    manager.store = store
    summary = {
        "symbols": {"NEARUSDT": {"price": 2.30}},
        "errors": [], "notification_failures": 0,
    }
    scan_time = datetime(2026, 12, 16, 5, 0, tzinfo=timezone.utc)
    try:
        await manager._notify_hourly_opportunity_review(summary, now=scan_time)
        await manager._notify_hourly_opportunity_review(summary, now=scan_time)
        assert len(sent) == 1
        assert "2026-12-16 06:00 WAT" in sent[0]
        assert "2.3" in sent[0]
        assert "Entry has not been reached" in sent[0]
        assert summary["hourly_opportunity_review"] == "DELIVERED"
    finally:
        store.close()


@pytest.mark.asyncio
async def test_hourly_review_warns_when_price_has_passed_through_entry_zone(
    tmp_path, monkeypatch,
):
    store = Store(tmp_path / "hourly-review-through-zone.sqlite3")
    sent = []

    async def fake_notify(message, **kwargs):
        sent.append(message)
        return True

    monkeypatch.setattr("kings.manager.notify", fake_notify)
    store.add_signal({
        "symbol": "NEARUSDT", "side": "LONG", "method": "4H_DEMAND_FIRST_TOUCH",
        "entry_low": 10.0, "entry_high": 11.0, "stop": 9.0,
        "targets": [13.0, 14.0, 15.0], "structural_invalidation": 9.0,
        "rationale": "test", "grade": "RULE-QUALIFIED", "rr_to_tp1": 2.0,
        "created_at": "2026-12-16T04:00:00+00:00", "source_candle_close": 1,
        "setup_level": 10.5,
    })
    manager = KingsManager.__new__(KingsManager)
    manager.store = store
    summary = {"symbols": {"NEARUSDT": {"price": 9.5}}, "errors": []}
    try:
        await manager._notify_hourly_opportunity_review(
            summary, now=datetime(2026, 12, 16, 5, 0, tzinfo=timezone.utc)
        )
        assert len(sent) == 1
        assert "Price moved through the entry zone" in sent[0]
        assert "if still unfilled, cancel it" in sent[0]
    finally:
        store.close()
