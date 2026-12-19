import asyncio

from kings.manager import KingsManager
from kings.storage import Store
from kings.telegram_ui import dashboard_text, monthly_report_text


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


def test_monthly_report_filters_confirmed_outcomes_and_separates_opportunities(tmp_path):
    store = Store(tmp_path / "monthly-edge.sqlite3")
    try:
        january_win = _add_closed_trade(store, "WIN", 0)
        january_loss = _add_closed_trade(store, "LOSS", 1)
        february_win = _add_closed_trade(store, "WIN", 2)
        store.db.execute(
            "UPDATE trades SET closed_at='2026-02-15T12:00:00+00:00' WHERE id=?",
            (february_win,),
        )
        store.db.execute(
            "INSERT INTO opportunity_outcome_archive "
            "(month,symbol,side,method,engine,lifecycle_status,opportunity_count,entry_touch_count,archived_at) "
            "VALUES('2026-01','AAVEUSDT','LONG','4H_BREAKOUT_RETEST','4H','INVALIDATED',3,2,'2026-02-01T00:00:00+00:00')"
        )
        store.db.execute(
            "INSERT INTO signals(symbol,side,method,lifecycle_status,payload,created_at,updated_at) "
            "VALUES('NEARUSDT','SHORT','4H_BREAKDOWN_RETEST','EXPIRED','{}','2026-01-10T00:00:00+00:00','2026-01-20T00:00:00+00:00')"
        )
        store.db.commit()

        report = store.edge_report(month="2026-01")
        text = monthly_report_text("2026-01", store)
        assert report["closed_confirmed_trades"] == 2
        assert report["overall"]["wins"] == 1
        assert report["overall"]["losses"] == 1
        assert report["breakdowns"]["engine"][0]["engine"] == "4H"
        assert store.monthly_opportunity_summary("2026-01") == {
            "invalidated": {"count": 3, "observed_entry_touches": 2},
            "expired": {"count": 1, "observed_entry_touches": 0},
        }
        assert "Sample: 2 · Wins: 1 · Losses: 1" in text
        assert "Invalidated: 3 · Expired: 1" in text
        assert "not proof of execution" in text
        assert "small sample" in text
        assert "never counted as trades" in text
    finally:
        store.close()


def test_monthly_report_breakdowns_exclude_prior_month_trades(tmp_path):
    store = Store(tmp_path / "monthly-edge-breakdown-scope.sqlite3")
    try:
        january = _add_closed_trade(store, "WIN", 0)
        february = _add_closed_trade(store, "LOSS", 1)
        store.db.execute(
            "UPDATE trades SET closed_at=? WHERE id=?",
            ("2026-01-31T12:00:00+00:00", january),
        )
        store.db.execute(
            "UPDATE trades SET closed_at=? WHERE id=?",
            ("2026-02-01T12:00:00+00:00", february),
        )
        store.db.commit()

        report = store.edge_report(month="2026-02")

        assert report["closed_confirmed_trades"] == 1
        assert report["overall"]["losses"] == 1
        assert report["overall"]["wins"] == 0
        assert report["breakdowns"]["symbol"][0]["sample_size"] == 1
        assert report["breakdowns"]["symbol"][0]["losses"] == 1
    finally:
        store.close()


def test_monthly_report_rejects_invalid_calendar_month(tmp_path):
    store = Store(tmp_path / "monthly-edge-invalid.sqlite3")
    try:
        for month in ("2026-13", "2026-2", "2026-00"):
            try:
                store.edge_report(month=month)
            except ValueError as exc:
                assert "YYYY-MM" in str(exc)
            else:
                raise AssertionError(f"accepted invalid month {month}")
    finally:
        store.close()
