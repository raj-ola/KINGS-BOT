import json
import pytest

from kings.storage import Store
from kings.manager import KingsManager


def signal_payload():
    return {
        "symbol": "NEARUSDT", "side": "LONG", "method": "4H_DEMAND_FIRST_TOUCH",
        "entry_low": 10.0, "entry_high": 11.0, "stop": 9.0,
        "targets": [13.0, 14.0, 15.0], "structural_invalidation": 9.0,
        "rationale": "test", "grade": "RULE-QUALIFIED", "rr_to_tp1": 2.0,
        "created_at": "2026-12-12T00:00:00+00:00", "source_candle_close": 100,
        "status": "ACTIONABLE_SIGNAL", "setup_level": 10.5,
    }


@pytest.mark.asyncio
async def test_live_stream_signal_entry_touch_notifies_once(tmp_path, monkeypatch):
    store = Store(tmp_path / "live.sqlite3")
    sent = []
    async def fake_notify(message):
        sent.append(message)
        return True
    monkeypatch.setattr("kings.manager.notify", fake_notify)
    store.add_signal(signal_payload())
    manager = KingsManager.__new__(KingsManager)
    manager.store = store
    try:
        event = {"symbol": "NEARUSDT", "payload": {"e": "markPriceUpdate", "p": "10.5"}}
        await manager._on_market_event(event)
        await manager._on_market_event(event)
        assert len(sent) == 1
        assert "ENTRY ZONE TOUCHED · OBSERVED" in sent[0]
        assert "no fill is inferred" in sent[0]
    finally:
        store.close()


@pytest.mark.asyncio
async def test_each_signal_lifecycle_touch_is_a_separate_notification(tmp_path, monkeypatch):
    store = Store(tmp_path / "separate-lifecycle-messages.sqlite3")
    sent = []

    async def fake_notify(message):
        sent.append(message)
        return True

    monkeypatch.setattr("kings.manager.notify", fake_notify)
    first = signal_payload()
    second = signal_payload()
    second.update({
        "entry_low": 10.2, "entry_high": 11.2,
        "structural_invalidation": 9.2, "stop": 9.2,
        "setup_level": 10.7,
    })
    store.add_signal(first)
    store.add_signal(second)
    manager = KingsManager.__new__(KingsManager)
    manager.store = store
    try:
        await manager._on_market_event({
            "symbol": "NEARUSDT",
            "payload": {"e": "markPriceUpdate", "p": "10.5"},
        })
        assert len(sent) == 2
        assert all("ENTRY ZONE TOUCHED" in text for text in sent)
        assert "Signal ID" in sent[0] and "Signal ID" in sent[1]
        assert sent[0].count("KINGS · SIGNAL LIFECYCLE") == 1
        assert sent[1].count("KINGS · SIGNAL LIFECYCLE") == 1
    finally:
        store.close()


def test_market_touch_persistence_is_idempotent(tmp_path):
    store = Store(tmp_path / "touch.sqlite3")
    try:
        assert store.record_market_touch("TRADE", 4, 1, "OBSERVED_TP1_PRICE_TOUCH", 12.5)
        assert not store.record_market_touch("TRADE", 4, 1, "OBSERVED_TP1_PRICE_TOUCH", 12.6)
    finally:
        store.close()

@pytest.mark.asyncio
async def test_unfilled_signal_never_announces_tp_or_trade_stop(tmp_path, monkeypatch):
    store = Store(tmp_path / "unfilled.sqlite3")
    sent = []
    async def fake_notify(message):
        sent.append(message)
        return True
    monkeypatch.setattr("kings.manager.notify", fake_notify)
    store.add_signal(signal_payload())
    manager = KingsManager.__new__(KingsManager)
    manager.store = store
    try:
        # The price crosses TP1, but there is no user-confirmed open trade.
        await manager._on_market_event({"symbol": "NEARUSDT", "payload": {"e": "markPriceUpdate", "p": "13.5"}})
        assert sent == []
        # A stop-side crossing invalidates the setup, not a claimed trade loss.
        await manager._on_market_event({"symbol": "NEARUSDT", "payload": {"e": "markPriceUpdate", "p": "8.9"}})
        assert len(sent) == 1
        assert "INVALIDATION LEVEL CROSSED · REVIEW" in sent[0]
        assert "STOP_CONFIRMED" not in sent[0]
    finally:
        store.close()

@pytest.mark.asyncio
async def test_market_monitor_health_tracks_event_latency_and_counts(tmp_path):
    import time
    store = Store(tmp_path / "monitor-health.sqlite3")
    manager = KingsManager.__new__(KingsManager)
    manager.store = store
    manager.market_monitor = {"last_event_at": None, "last_event_delay_ms": None,
                             "events_processed": 0, "notification_failures": 0}
    try:
        event_time = int(time.time() * 1000) - 25
        await manager._on_market_event({"symbol": "NEARUSDT", "payload": {
            "e": "markPriceUpdate", "p": "10.0", "E": event_time,
        }})
        health = manager.market_monitor_health()
        assert health["events_processed"] == 1
        assert health["last_event_at"] is not None
        assert health["last_event_delay_ms"] >= 25
        assert health["notification_failures"] == 0
    finally:
        store.close()
