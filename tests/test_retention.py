from datetime import datetime, timedelta, timezone
import json

from kings.storage import Store


def _insert_terminal_signal(store, key, status, updated_at, *, entry_touch=False):
    level = 10.1 + len(store.recent_signals(limit=100)) * 0.1
    result = store.add_signal({
        "symbol": "NEARUSDT", "side": "LONG", "method": "4H_DEMAND_FIRST_TOUCH",
        "entry_low": level - 0.1, "entry_high": level + 0.1, "stop": 9.5,
        "targets": [11, 12, 13], "setup_level": level,
        "engine": "4H", "rationale": "test",
        "grade": "TEST", "status": "ACTIONABLE_SIGNAL",
        "signal_key": key,
    })
    signal_id = result["signal_id"]
    store.db.execute(
        "UPDATE signals SET lifecycle_status=?,status=?,updated_at=? WHERE id=?",
        (status, status, updated_at, signal_id),
    )
    store.db.commit()
    if entry_touch:
        store.record_market_touch("SIGNAL", signal_id, 1, "ENTRY_ZONE_TOUCH", level)
    return signal_id


def test_monthly_archive_prunes_terminal_detail_but_preserves_outcome_rates(tmp_path):
    store = Store(tmp_path / "monthly-retention.sqlite3")
    try:
        old = "2026-02-18T10:00:00+00:00"
        invalid_id = _insert_terminal_signal(
            store, "old-invalid", "INVALIDATED", old, entry_touch=True
        )
        expired_id = _insert_terminal_signal(store, "old-expired", "EXPIRED", old)
        current_id = _insert_terminal_signal(
            store, "current-invalid", "INVALIDATED", "2026-03-02T10:00:00+00:00"
        )
        trade_id = store.add_trade({
            "symbol": "AAVEUSDT", "side": "SHORT", "entry_price": 100,
            "quantity": 1, "stop_price": 110, "targets": [90], "engine": "4H",
        })
        store.event(trade_id, "TP1_CONFIRMED", price=90)
        linked_trade_id = store.add_trade({
            "symbol": "NEARUSDT", "side": "LONG", "entry_price": 10,
            "quantity": 1, "stop_price": 9.5, "targets": [11],
            "source_signal_id": invalid_id,
        })

        before = store.performance()
        assert before["invalidated"] == 2
        assert before["expired"] == 1
        archived = store.archive_terminal_opportunities_before(
            datetime(2026, 3, 1, tzinfo=timezone.utc)
        )
        after = store.performance()

        assert archived == 2
        assert store.get_signal(invalid_id) is None
        assert store.get_signal(expired_id) is None
        assert store.get_signal(current_id) is not None
        assert store.db.execute(
            "SELECT COUNT(*) FROM market_touch_events WHERE owner_id=?", (invalid_id,)
        ).fetchone()[0] == 0
        assert after["invalidated"] == before["invalidated"]
        assert after["expired"] == before["expired"]
        assert after["resolved_outcomes"] == before["resolved_outcomes"]
        assert after["wins"] == 1
        assert trade_id in {row["id"] for row in store.trades()}
        linked = next(row for row in store.trades() if row["id"] == linked_trade_id)
        assert linked["source_signal_method"] == "4H_DEMAND_FIRST_TOUCH"
        assert after["by"]["method"]["4H_DEMAND_FIRST_TOUCH"]["invalidated"] == 2
        assert store.db.execute(
            "SELECT SUM(opportunity_count),SUM(entry_touch_count) "
            "FROM opportunity_outcome_archive"
        ).fetchone()[:] == (2, 1)

        assert store.archive_terminal_opportunities_before(
            datetime(2026, 3, 1, tzinfo=timezone.utc)
        ) == 0
        assert store.performance()["invalidated"] == before["invalidated"]
    finally:
        store.close()


def test_scan_run_summaries_older_than_24_hours_are_pruned(tmp_path):
    store = Store(tmp_path / "scan-retention.sqlite3")
    try:
        now = datetime.now(timezone.utc)
        store.record_run("OK", {"market_overview": {"large": "old"}},
                         (now - timedelta(hours=30)).isoformat())
        store.record_run("OK", {"market_overview": {"small": "recent"}},
                         now.isoformat())
        rows = store.db.execute(
            "SELECT started_at,summary FROM scan_runs ORDER BY id"
        ).fetchall()
        assert len(rows) == 1
        assert json.loads(rows[0]["summary"])["market_overview"] == {"small": "recent"}
    finally:
        store.close()
