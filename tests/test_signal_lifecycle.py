
import json
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from kings.storage import Store


def demand_signal(
    setup_level=2.498,
    source_close=100,
    entry_shift=0.0,
):
    return {
        "symbol": "NEARUSDT",
        "side": "LONG",
        "method": "4H_DEMAND_FIRST_TOUCH",
        "entry_low": 2.47884286 + entry_shift,
        "entry_high": 2.51077143 + entry_shift,
        "stop": 2.42882143 + entry_shift,
        "targets": [2.997, 3.08214286, 3.16728571],
        "structural_invalidation": 2.42882143 + entry_shift,
        "rationale": "4H pivot support.",
        "grade": "RULE-QUALIFIED",
        "rr_to_tp1": 7.61,
        "created_at": "2026-12-12T08:00:00+00:00",
        "source_candle_close": source_close,
        "status": "ACTIONABLE_SIGNAL",
        "setup_level": setup_level,
    }


def supply_signal(
    setup_level=2.997,
    source_close=100,
    entry_shift=0.0,
):
    return {
        "symbol": "NEARUSDT",
        "side": "SHORT",
        "method": "4H_SUPPLY_FIRST_TOUCH",
        "entry_low": 2.98422857 + entry_shift,
        "entry_high": 3.01615714 + entry_shift,
        "stop": 3.06617857 + entry_shift,
        "targets": [2.498, 2.41285714, 2.32771429],
        "structural_invalidation": 3.06617857 + entry_shift,
        "rationale": "4H pivot resistance.",
        "grade": "RULE-QUALIFIED",
        "rr_to_tp1": 7.61,
        "created_at": "2026-12-12T08:00:00+00:00",
        "source_candle_close": source_close,
        "status": "ACTIONABLE_SIGNAL",
        "setup_level": setup_level,
    }


def breakdown_signal(source_close=200):
    return {
        "symbol": "AAVEUSDT",
        "side": "SHORT",
        "method": "4H_BREAKDOWN_RETEST",
        "entry_low": 88.59692857,
        "entry_high": 89.14245714,
        "stop": 90.56689286,
        "targets": [82.46471429, 80.04014286, 77.61557143],
        "structural_invalidation": 90.56689286,
        "rationale": "Completed 4H breakdown and retest.",
        "grade": "RULE-QUALIFIED",
        "rr_to_tp1": 3.77,
        "created_at": "2026-12-12T08:00:00+00:00",
        "source_candle_close": source_close,
        "status": "ACTIONABLE_SIGNAL",
        "setup_level": 88.9,
    }


def make_store(tmp_path):
    return Store(tmp_path / "signal_lifecycle.sqlite3")


@pytest.mark.parametrize(
    "factory",
    [demand_signal, supply_signal],
    ids=["NEAR-long-demand-repeat", "NEAR-short-supply-repeat"],
)
def test_same_near_poi_on_new_candle_refreshes_existing_signal(
    tmp_path,
    factory,
):
    store = make_store(tmp_path)

    try:
        first = store.add_signal(factory(source_close=100))

        assert first["action"] == "CREATED"
        assert first["should_alert"] is True

        second = store.add_signal(
            factory(
                source_close=200,
                entry_shift=0.00005,
            )
        )

        assert second["action"] == "REFRESHED"
        assert second["should_alert"] is False
        assert second["signal_id"] == first["signal_id"]

        records = store.recent_signals()

        assert len(records) == 1
        assert records[0]["revision"] == 2
        assert records[0]["lifecycle_status"] == "ACTIVE"

        history = store.signal_history(first["signal_id"])

        assert [event["event_type"] for event in history] == [
            "CREATED",
            "REFRESHED",
        ]

    finally:
        store.close()


def test_repeated_same_candle_does_not_create_revision_spam(tmp_path):
    store = make_store(tmp_path)

    try:
        first = store.add_signal(demand_signal(source_close=100))

        second = store.add_signal(demand_signal(source_close=100))

        assert first["action"] == "CREATED"
        assert second["action"] == "UNCHANGED"
        assert second["should_alert"] is False

        records = store.recent_signals()
        history = store.signal_history(first["signal_id"])

        assert len(records) == 1
        assert records[0]["revision"] == 1
        assert len(history) == 1

    finally:
        store.close()


def test_new_aave_breakdown_retest_creates_new_opportunity(tmp_path):
    store = make_store(tmp_path)

    try:
        near = store.add_signal(demand_signal())
        aave = store.add_signal(breakdown_signal())

        assert near["action"] == "CREATED"
        assert aave["action"] == "CREATED"
        assert aave["should_alert"] is True

        assert near["signal_id"] != aave["signal_id"]

        records = store.recent_signals()

        assert len(records) == 2

    finally:
        store.close()


def test_material_change_updates_same_opportunity_and_preserves_snapshot(
    tmp_path,
):
    store = make_store(tmp_path)

    try:
        first = store.add_signal(demand_signal(source_close=100))

        updated = store.add_signal(
            demand_signal(
                source_close=200,
                entry_shift=0.01,
            )
        )

        assert updated["action"] == "MATERIALLY_UPDATED"
        assert updated["should_alert"] is True
        assert updated["signal_id"] == first["signal_id"]
        assert updated["revision"] == 2

        history = store.signal_history(first["signal_id"])

        assert len(history) == 2
        assert history[0]["event_type"] == "CREATED"
        assert history[1]["event_type"] == "MATERIALLY_UPDATED"

        original = json.loads(history[0]["snapshot_json"])
        revised = json.loads(history[1]["snapshot_json"])

        assert original["entry_low"] != revised["entry_low"]

    finally:
        store.close()


def test_different_poi_creates_separate_opportunity(tmp_path):
    store = make_store(tmp_path)

    try:
        first = store.add_signal(
            demand_signal(setup_level=2.498)
        )

        second = store.add_signal(
            demand_signal(
                setup_level=2.53,
                source_close=200,
            )
        )

        assert first["action"] == "CREATED"
        assert second["action"] == "CREATED"
        assert first["signal_id"] != second["signal_id"]

        assert len(store.recent_signals()) == 2

    finally:
        store.close()


def test_absent_signal_moves_to_watching_not_invalidated(tmp_path):
    store = make_store(tmp_path)

    try:
        result = store.add_signal(demand_signal())

        changed = store.mark_missing_signals_watching(
            "NEARUSDT",
            [],
        )

        record = store.recent_signals()[0]

        assert changed == 1
        assert record["id"] == result["signal_id"]
        assert record["lifecycle_status"] == "WATCHING"

        history = store.signal_history(result["signal_id"])

        assert history[-1]["event_type"] == "WATCHING"

    finally:
        store.close()


def test_structural_price_crossing_invalidates_long(tmp_path):
    store = make_store(tmp_path)

    try:
        result = store.add_signal(demand_signal())

        changed = store.update_signal_lifecycle(
            "NEARUSDT",
            current_price=2.42,
        )

        record = store.recent_signals()[0]

        assert changed["invalidated"] == 1
        assert changed["expired"] == 0
        assert record["lifecycle_status"] == "INVALIDATED"

        history = store.signal_history(result["signal_id"])

        assert history[-1]["event_type"] == "INVALIDATED"

    finally:
        store.close()


def test_structural_price_crossing_invalidates_short(tmp_path):
    store = make_store(tmp_path)

    try:
        result = store.add_signal(supply_signal())

        changed = store.update_signal_lifecycle(
            "NEARUSDT",
            current_price=3.07,
        )

        record = store.recent_signals()[0]

        assert changed["invalidated"] == 1
        assert changed["expired"] == 0
        assert record["lifecycle_status"] == "INVALIDATED"

        history = store.signal_history(result["signal_id"])
        assert history[-1]["event_type"] == "INVALIDATED"

    finally:
        store.close()


def test_tp1_consumed_expires_original_short_opportunity(tmp_path):
    store = make_store(tmp_path)

    try:
        result = store.add_signal(supply_signal())

        changed = store.update_signal_lifecycle(
            "NEARUSDT",
            current_price=2.49,
        )

        record = store.recent_signals()[0]

        assert changed["expired"] == 1
        assert changed["invalidated"] == 0
        assert record["lifecycle_status"] == "EXPIRED"

        history = store.signal_history(result["signal_id"])
        assert history[-1]["event_type"] == "EXPIRED"

    finally:
        store.close()

def test_tp1_consumed_expires_original_entry_opportunity(tmp_path):
    store = make_store(tmp_path)

    try:
        result = store.add_signal(demand_signal())

        changed = store.update_signal_lifecycle(
            "NEARUSDT",
            current_price=3.00,
        )

        record = store.recent_signals()[0]

        assert changed["expired"] == 1
        assert record["lifecycle_status"] == "EXPIRED"

        history = store.signal_history(result["signal_id"])

        assert history[-1]["event_type"] == "EXPIRED"

    finally:
        store.close()


def test_terminal_signal_reopens_only_on_new_candle_generation(tmp_path):
    store = make_store(tmp_path)

    try:
        first = store.add_signal(
            demand_signal(source_close=100)
        )

        store.update_signal_lifecycle(
            "NEARUSDT",
            current_price=2.42,
        )

        # A new generation starts a new 12-hour lifecycle window even though
        # the canonical signal row preserves its original creation timestamp.
        stale_first_seen = (datetime.now(timezone.utc) - timedelta(hours=13)).isoformat()
        store.db.execute(
            "UPDATE signals SET first_seen_at=? WHERE id=?",
            (stale_first_seen, first["signal_id"]),
        )
        store.db.commit()

        same_candle = store.add_signal(
            demand_signal(source_close=100)
        )

        assert same_candle["action"] == "TERMINAL"
        assert same_candle["should_alert"] is False
        assert same_candle["generation"] == 1

        reopened = store.add_signal(
            demand_signal(source_close=200)
        )

        assert reopened["action"] == "REOPENED"
        assert reopened["should_alert"] is True
        assert reopened["signal_id"] == first["signal_id"]
        assert reopened["generation"] == 2
        assert reopened["revision"] == 1
        assert reopened["lifecycle_status"] == "ACTIVE"
        row = store.db.execute(
            "SELECT first_seen_at,created_at FROM signals WHERE id=?",
            (first["signal_id"],),
        ).fetchone()
        assert row["first_seen_at"] != stale_first_seen
        assert row["created_at"] == "2026-12-12T08:00:00+00:00"
        after_reopen = store.update_signal_lifecycle(
            "NEARUSDT", current_price=2.5, max_age_hours=12,
        )
        assert after_reopen["expired"] == 0
        assert store.recent_signals()[0]["lifecycle_status"] == "ACTIVE"

        history = store.signal_history(first["signal_id"])

        assert [event["event_type"] for event in history] == [
            "CREATED",
            "INVALIDATED",
            "REOPENED",
        ]

    finally:
        store.close()


def test_watching_lifecycle_survives_database_restart(tmp_path):
    db_path = tmp_path / "restart_test.sqlite3"

    store = Store(db_path)

    result = store.add_signal(demand_signal())

    store.mark_missing_signals_watching("NEARUSDT", [])
    store.close()

    reopened = Store(db_path)

    try:
        record = reopened.recent_signals()[0]

        assert record["id"] == result["signal_id"]
        assert record["lifecycle_status"] == "WATCHING"

    finally:
        reopened.close()


def test_legacy_duplicate_migration_preserves_history_and_trades(
    tmp_path,
):
    db_path = tmp_path / "legacy.sqlite3"

    connection = sqlite3.connect(db_path)

    connection.executescript("""
        CREATE TABLE signals(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            signal_key TEXT UNIQUE,
            symbol TEXT,
            side TEXT,
            method TEXT,
            status TEXT,
            payload TEXT,
            created_at TEXT,
            last_alert TEXT
        );

        CREATE TABLE trades(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT,
            side TEXT,
            entry_price REAL,
            quantity REAL,
            stop_price REAL,
            targets TEXT,
            best_favourable REAL,
            status TEXT,
            source_signal_id INTEGER,
            notes TEXT,
            created_at TEXT,
            updated_at TEXT
        );

        CREATE TABLE trade_events(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            trade_id INTEGER,
            event_type TEXT,
            price REAL,
            quantity REAL,
            notes TEXT,
            created_at TEXT
        );
    """)

    original = demand_signal(source_close=100)
    original["created_at"] = "2026-12-12T10:00:00+02:00"
    repeated = demand_signal(
        source_close=200,
        entry_shift=-0.00005,
    )
    repeated["created_at"] = "2026-12-12T09:00:00+00:00"

    connection.execute("""
        INSERT INTO signals
        (
            signal_key,
            symbol,
            side,
            method,
            status,
            payload,
            created_at
        )
        VALUES(?,?,?,?,?,?,?)
    """, (
        "legacy-near-demand-100",
        original["symbol"],
        original["side"],
        original["method"],
        original["status"],
        json.dumps(original),
        original["created_at"],
    ))

    connection.execute("""
        INSERT INTO signals
        (
            signal_key,
            symbol,
            side,
            method,
            status,
            payload,
            created_at
        )
        VALUES(?,?,?,?,?,?,?)
    """, (
        "legacy-near-demand-200",
        repeated["symbol"],
        repeated["side"],
        repeated["method"],
        repeated["status"],
        json.dumps(repeated),
        repeated["created_at"],
    ))

    connection.execute("""
        INSERT INTO trades
        (
            symbol,
            side,
            entry_price,
            quantity,
            stop_price,
            targets,
            status,
            source_signal_id
        )
        VALUES(?,?,?,?,?,?,?,?)
    """, (
        "NEARUSDT",
        "LONG",
        2.50,
        2.0,
        2.42,
        json.dumps([2.8, 2.9, 3.0]),
        "OPEN",
        1,
    ))

    connection.execute("""
        INSERT INTO trade_events
        (trade_id,event_type,price,quantity,notes,created_at)
        VALUES(?,?,?,?,?,?)
    """, (
        1,
        "USER_CONFIRMED_FILL",
        2.50,
        2.0,
        "Historical confirmed fill",
        "2026-12-12T08:00:00+00:00",
    ))

    connection.commit()
    connection.close()

    store = Store(db_path)

    try:
        all_rows = store.db.execute("""
            SELECT *
            FROM signals
            ORDER BY id
        """).fetchall()

        assert len(all_rows) == 2

        assert all_rows[0]["lifecycle_status"] == "ACTIVE"
        assert all_rows[0]["canonical_signal_id"] == 1

        assert all_rows[1]["lifecycle_status"] == "SUPERSEDED"
        assert all_rows[1]["superseded_by"] == 1

        canonical = store.recent_signals()

        assert len(canonical) == 1
        assert canonical[0]["id"] == 1
        canonical_payload = json.loads(canonical[0]["payload"])

        # The oldest record remains canonical, but receives the
        # newest legacy signal geometry.
        assert canonical[0]["first_seen_at"] == original["created_at"]
        assert canonical[0]["last_seen_at"] == repeated["created_at"]
        assert canonical[0]["last_source_candle_close"] == 200
        assert canonical_payload["source_candle_close"] == 200
        assert canonical_payload["entry_low"] == pytest.approx(
            repeated["entry_low"]
        )
        assert canonical_payload["entry_high"] == pytest.approx(
            repeated["entry_high"]
        )
        assert canonical_payload["stop"] == pytest.approx(
            repeated["stop"]
        )
        assert canonical_payload["targets"] == repeated["targets"]
        assert canonical_payload["setup_level"] == pytest.approx(
            original["setup_level"]
        )

        history = store.signal_history(1)

        assert [event["event_type"] for event in history] == [
            "CREATED",
            "LEGACY_MERGED",
        ]

        assert len(store.trades()) == 1
        assert len(store.trade_events(1)) == 1

        original_trade = store.trades()[0]

        assert original_trade["source_signal_id"] == 1
        assert original_trade["remaining_quantity"] == 2.0

        event_count = len(history)

    finally:
        store.close()

    # Opening the database a second time must not repeat migration events.
    second_open = Store(db_path)

    try:
        history_after_restart = second_open.signal_history(1)

        assert len(history_after_restart) == event_count
        assert len(second_open.trades()) == 1
        assert len(second_open.trade_events(1)) == 1

    finally:
        second_open.close()

def test_older_candle_cannot_overwrite_newer_opportunity(tmp_path):
    store = make_store(tmp_path)

    try:
        first = store.add_signal(
            demand_signal(source_close=200)
        )

        before = store.db.execute(
            """
            SELECT payload, revision, generation, lifecycle_status,
                   last_source_candle_close
            FROM signals
            WHERE id=?
            """,
            (first["signal_id"],),
        ).fetchone()

        history_before = store.signal_history(first["signal_id"])

        stale = store.add_signal(
            demand_signal(
                source_close=100,
                entry_shift=0.01,
            )
        )

        after = store.db.execute(
            """
            SELECT payload, revision, generation, lifecycle_status,
                   last_source_candle_close
            FROM signals
            WHERE id=?
            """,
            (first["signal_id"],),
        ).fetchone()

        history_after = store.signal_history(first["signal_id"])

        assert stale["action"] == "STALE"
        assert stale["should_alert"] is False
        assert stale["signal_id"] == first["signal_id"]

        assert tuple(after) == tuple(before)
        assert history_after == history_before

        saved_payload = json.loads(after["payload"])
        assert saved_payload["source_candle_close"] == 200
        assert saved_payload["entry_low"] == demand_signal(
            source_close=200
        )["entry_low"]

    finally:
        store.close()

