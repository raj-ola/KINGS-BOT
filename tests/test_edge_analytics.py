import asyncio

from kings.manager import KingsManager
from kings.storage import Store
from kings.telegram_ui import dashboard_text


def _add_closed_trade(store, outcome, index):
    trade_id = store.add_trade({
        "symbol": "AAVEUSDT", "side": "LONG", "entry_price": 100,
        "quantity": 1, "stop_price": 90, "targets": [110, 120, 130],
        "engine": "4H", "source_signal_method": "4H_BREAKOUT_RETEST",
        "source_signal_snapshot": {
            "method": "4H_BREAKOUT_RETEST", "engine": "4H",
            "grade": "RULE-QUALIFIED", "liquidity": {"status": "NEUTRAL"},
        },
    })
    if outcome == "WIN":
        store.event(trade_id, "TP1_CONFIRMED", price=110)
    else:
        store.event(trade_id, "STRUCTURAL_SL_CONFIRMED", price=90)
    store.db.execute(
        "UPDATE trades SET closed_at=? WHERE id=?",
        (f"2026-01-{1 + index // 2:02d}T{index % 24:02d}:00:00+00:00", trade_id),
    )
    store.db.commit()
    return trade_id


def test_edge_review_says_insufficient_data_without_confirmed_trades(tmp_path):
    store = Store(tmp_path / "edge-empty.sqlite3")
    try:
        report = store.edge_report()
        text = dashboard_text("edge", store)
        assert report["status"] == "INSUFFICIENT_DATA"
        assert report["closed_confirmed_trades"] == 0
        assert report["candidate_patterns"] == []
        assert report["decay_reviews"] == []
        assert "Closed trade sample: 0" in text
        assert "No winning pattern sample yet" in text
        assert "no strategy changes are made automatically" in text
    finally:
        store.close()


def test_winners_create_candidates_losses_guard_and_recent_decay_is_flagged(tmp_path):
    store = Store(tmp_path / "edge-decay.sqlite3")
    try:
        for index in range(30):
            _add_closed_trade(store, "WIN" if index < 20 else "LOSS", index)

        report = store.edge_report()
        candidate = report["candidate_patterns"][0]
        assert report["status"] == "REVIEW"
        assert report["closed_confirmed_trades"] == 30
        assert candidate["candidate"] is True
        assert candidate["wins"] == 20
        assert candidate["losses"] == 10
        assert candidate["gross_expectancy_r"] > 0
        assert candidate["gross_profit_factor"] == 2
        assert candidate["max_drawdown_r"] == 10
        assert report["decay_reviews"][0]["flag"] == "REVIEW_RECENT_DECAY"
        assert report["decay_reviews"][0]["recent_gross_expectancy_r"] == -1
        assert report["net_metrics_available"] is False
    finally:
        store.close()


def test_original_signal_snapshot_and_risk_basis_survive_stop_revision(tmp_path):
    store = Store(tmp_path / "edge-snapshot.sqlite3")
    try:
        signal = store.add_signal({
            "symbol": "NEARUSDT", "side": "LONG", "method": "4H_DEMAND_FIRST_TOUCH",
            "entry_low": 10, "entry_high": 10.2, "stop": 9,
            "targets": [11, 12, 13], "setup_level": 10.1,
            "engine": "4H", "grade": "RULE-QUALIFIED", "rationale": "test",
        })
        trade_id = store.add_trade({
            "symbol": "NEARUSDT", "side": "LONG", "entry_price": 10,
            "quantity": 2, "stop_price": 9, "targets": [11, 12, 13],
            "source_signal_id": signal["signal_id"],
        })
        store.event(trade_id, "STOP_REVISED", price=9.5)
        trade = store.trades()[0]
        assert trade["initial_stop_price"] == 9
        assert trade["stop_price"] == 9.5
        assert trade["source_signal_method"] == "4H_DEMAND_FIRST_TOUCH"
        assert '"grade": "RULE-QUALIFIED"' in trade["source_signal_snapshot"]
    finally:
        store.close()


def test_edge_decay_notice_is_deduplicated_and_review_only(tmp_path, monkeypatch):
    store = Store(tmp_path / "edge-notice.sqlite3")
    manager = KingsManager.__new__(KingsManager)
    manager.store = store
    store.edge_report = lambda: {"decay_reviews": [{
        "method": "4H_BREAKOUT_RETEST", "engine": "4H",
        "symbol": "AAVEUSDT", "side": "LONG",
        "recent_sample": 10, "recent_gross_expectancy_r": -0.2,
        "prior_sample": 20, "prior_gross_expectancy_r": 0.4,
    }]}
    messages = []

    async def fake_notify(message, **kwargs):
        messages.append(message)
        return True

    monkeypatch.setattr("kings.manager.notify", fake_notify)
    try:
        asyncio.run(manager._notify_edge_reviews())
        asyncio.run(manager._notify_edge_reviews())
        assert len(messages) == 1
        assert "Review this edge manually" in messages[0]
        assert "has not changed any strategy rules" in messages[0]
    finally:
        store.close()
