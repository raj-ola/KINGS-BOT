import sqlite3

import pytest

from kings.storage import Store
from kings.trade_rules import validate_trade


def make_store(tmp_path):
    return Store(tmp_path / "test_kings.sqlite3")


def valid_long():
    return {
        "symbol": "NEARUSDT",
        "side": "LONG",
        "entry_price": 5.00,
        "quantity": 2.0,
        "stop_price": 4.80,
        "targets": [5.40, 5.70, 6.00],
        "notes": "Test trade",
    }


def valid_short():
    return {
        "symbol": "AAVEUSDT",
        "side": "SHORT",
        "entry_price": 100.0,
        "quantity": 1.0,
        "stop_price": 103.0,
        "targets": [97.0, 94.0, 90.0],
    }


def test_valid_long_and_short_trade_geometry():
    for trade in (valid_long(), valid_short()):
        validate_trade(
            trade["symbol"],
            trade["side"],
            trade["entry_price"],
            trade["quantity"],
            trade["stop_price"],
            trade["targets"],
        )


@pytest.mark.parametrize("trade", [
    {**valid_long(), "stop_price": 5.10},
    {**valid_long(), "targets": [5.40, 5.30]},
    {**valid_long(), "symbol": "BTCUSDT"},
    {**valid_long(), "side": "BUY"},
    {**valid_short(), "stop_price": 99.0},
    {**valid_short(), "targets": [97.0, 98.0]},
    {**valid_short(), "quantity": -1.0},
    {**valid_long(), "entry_price": float("nan")},
    {**valid_long(), "targets": [5.40, float("inf")]},
])
def test_invalid_trade_geometry_is_rejected(trade):
    with pytest.raises(ValueError):
        validate_trade(
            trade["symbol"],
            trade["side"],
            trade["entry_price"],
            trade.get("quantity"),
            trade["stop_price"],
            trade["targets"],
        )


def test_storage_revalidates_trade_before_inserting(tmp_path):
    store = make_store(tmp_path)
    trade = valid_long()
    trade["stop_price"] = 5.10

    try:
        with pytest.raises(ValueError):
            store.add_trade(trade)

        assert store.trades() == []
    finally:
        store.close()


def test_trade_source_signal_must_match_symbol_and_side(tmp_path):
    store = make_store(tmp_path)
    signal = {
        "symbol": "NEARUSDT",
        "side": "LONG",
        "method": "4H_DEMAND_FIRST_TOUCH",
        "entry_low": 4.9,
        "entry_high": 5.1,
        "stop": 4.7,
        "targets": [5.5, 5.8],
        "structural_invalidation": 4.7,
        "source_candle_close": 100,
    }
    try:
        signal_id = store.add_signal(signal)["signal_id"]
        with pytest.raises(ValueError, match="symbol and side"):
            store.add_trade({
                "symbol": "AAVEUSDT",
                "side": "SHORT",
                "entry_price": 100,
                "quantity": 1,
                "stop_price": 110,
                "targets": [90],
                "source_signal_id": signal_id,
            })
        assert store.trades() == []
    finally:
        store.close()


def test_trade_and_event_idempotency_keys_do_not_double_apply(tmp_path):
    store = make_store(tmp_path)
    try:
        trade_id = store.add_trade(valid_long(), idempotency_key="fill-1")
        assert store.add_trade(valid_long(), idempotency_key="fill-1") == trade_id
        assert len(store.trades()) == 1

        first = store.event(
            trade_id,
            "PARTIAL_EXIT_CONFIRMED",
            price=5.40,
            quantity=0.5,
            idempotency_key="exit-1",
        )
        second = store.event(
            trade_id,
            "PARTIAL_EXIT_CONFIRMED",
            price=5.40,
            quantity=0.5,
            idempotency_key="exit-1",
        )
        trade = store.trades(open_only=True)[0]
        assert second == first
        assert trade["remaining_quantity"] == pytest.approx(1.5)
        assert trade["realized_pnl"] == pytest.approx(0.2)
        assert store.claim_notification("after-idempotent-event") is True
    finally:
        store.close()


def test_idempotency_key_cannot_be_reused_for_different_event(tmp_path):
    store = make_store(tmp_path)
    try:
        trade_id = store.add_trade(valid_long())
        store.event(trade_id, "PARTIAL_EXIT_CONFIRMED", price=5.40, quantity=0.5, idempotency_key="exit-1")
        with pytest.raises(ValueError, match="different event"):
            store.event(trade_id, "PARTIAL_EXIT_CONFIRMED", price=5.30, quantity=0.5, idempotency_key="exit-1")
    finally:
        store.close()


def test_partial_exit_reduces_remaining_quantity(tmp_path):
    store = make_store(tmp_path)

    try:
        trade_id = store.add_trade(valid_long())

        store.event(
            trade_id,
            "PARTIAL_EXIT_CONFIRMED",
            price=5.40,
            quantity=0.5,
        )

        trade = store.trades(open_only=True)[0]

        assert trade["quantity"] == 2.0
        assert trade["remaining_quantity"] == pytest.approx(1.5)
        assert trade["status"] == "OPEN"
    finally:
        store.close()


def test_partial_exit_cannot_exceed_remaining_quantity(tmp_path):
    store = make_store(tmp_path)

    try:
        trade_id = store.add_trade(valid_long())

        with pytest.raises(ValueError, match="exceeds remaining"):
            store.event(
                trade_id,
                "PARTIAL_EXIT_CONFIRMED",
                price=5.40,
                quantity=2.1,
            )

        trade = store.trades(open_only=True)[0]
        assert trade["remaining_quantity"] == 2.0
    finally:
        store.close()


def test_full_quantity_cannot_be_mislabelled_as_partial(tmp_path):
    store = make_store(tmp_path)

    try:
        trade_id = store.add_trade(valid_long())

        with pytest.raises(ValueError, match="entire position"):
            store.event(
                trade_id,
                "PARTIAL_EXIT_CONFIRMED",
                price=5.40,
                quantity=2.0,
            )

        assert store.trades(open_only=True)[0]["remaining_quantity"] == 2.0
    finally:
        store.close()


def test_closed_trade_rejects_duplicate_closure(tmp_path):
    store = make_store(tmp_path)

    try:
        trade_id = store.add_trade(valid_long())

        store.event(
            trade_id,
            "FULL_TP_CONFIRMED",
            price=5.40,
        )

        trade = store.trades()[0]
        assert trade["status"] == "CLOSED"
        assert trade["remaining_quantity"] == 0

        with pytest.raises(ValueError, match="already closed"):
            store.event(trade_id, "CLOSED", price=5.50)
    finally:
        store.close()


def test_confirmed_closure_requires_actual_exit_price(tmp_path):
    store = make_store(tmp_path)
    try:
        trade_id = store.add_trade(valid_long())
        with pytest.raises(ValueError, match="actual exit price"):
            store.event(trade_id, "FULL_TP_CONFIRMED")
        assert store.trades(open_only=True)[0]["status"] == "OPEN"
    finally:
        store.close()


def test_unknown_event_type_is_rejected(tmp_path):
    store = make_store(tmp_path)

    try:
        trade_id = store.add_trade(valid_long())

        with pytest.raises(ValueError, match="Unsupported"):
            store.event(trade_id, "PRICE_TOUCHED", price=5.40)

        assert store.trades(open_only=True)[0]["status"] == "OPEN"
    finally:
        store.close()


def test_partial_exit_requires_price_and_quantity(tmp_path):
    store = make_store(tmp_path)

    try:
        trade_id = store.add_trade(valid_long())

        with pytest.raises(ValueError, match="requires both"):
            store.event(
                trade_id,
                "PARTIAL_EXIT_CONFIRMED",
                price=5.40,
            )

        assert store.trades(open_only=True)[0]["remaining_quantity"] == 2.0
    finally:
        store.close()


def test_stop_revision_and_breakeven_protection_keep_trade_open(tmp_path):
    store = Store(tmp_path / "stop-revisions.sqlite3")
    try:
        trade_id = store.add_trade({
            "symbol": "NEARUSDT", "side": "LONG", "entry_price": 10,
            "quantity": 2, "stop_price": 9, "targets": [12, 13, 14],
        })
        revision_id = store.event(trade_id, "STOP_REVISED", price=10.5)
        trade = store.trades(open_only=True)[0]
        assert revision_id > 0
        assert trade["status"] == "OPEN"
        assert trade["stop_price"] == 10.5
        with pytest.raises(ValueError, match="entry price"):
            store.event(trade_id, "BREAKEVEN_PROTECTION_SET", price=10.2)
        breakeven_id = store.event(trade_id, "BREAKEVEN_PROTECTION_SET", price=10)
        assert breakeven_id > revision_id
        assert store.trades(open_only=True)[0]["status"] == "OPEN"
    finally:
        store.close()


def test_existing_database_migrates_without_losing_trades(tmp_path):
    db_path = tmp_path / "legacy.sqlite3"

    connection = sqlite3.connect(db_path)
    connection.execute("""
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
        )
    """)

    connection.execute("""
        INSERT INTO trades
        (symbol,side,entry_price,quantity,stop_price,targets,status)
        VALUES('NEARUSDT','LONG',5.0,3.0,4.8,'[5.4,5.7]','OPEN')
    """)

    connection.execute("""
        INSERT INTO trades
        (symbol,side,entry_price,quantity,stop_price,targets,status)
        VALUES('AAVEUSDT','SHORT',100.0,1.0,103.0,'[97,94]','CLOSED')
    """)

    connection.commit()
    connection.close()

    store = Store(db_path)

    try:
        trades = {
            trade["symbol"]: trade
            for trade in store.trades()
        }

        assert len(trades) == 2
        assert trades["NEARUSDT"]["remaining_quantity"] == 3.0
        assert trades["AAVEUSDT"]["remaining_quantity"] is None
        assert trades["AAVEUSDT"]["status"] == "CLOSED"
    finally:
        store.close()


def test_trade_events_returns_confirmed_events_in_order(tmp_path):
    store = make_store(tmp_path)
    trade_id = store.add_trade(valid_long())

    store.event(
        trade_id,
        "PARTIAL_EXIT_CONFIRMED",
        price=105.0,
        quantity=1.0,
        notes="User confirmed TP1 partial exit",
    )
    store.event(
        trade_id,
        "CLOSED",
        price=110.0,
        notes="User confirmed final closure",
    )

    events = store.trade_events(trade_id)

    assert [event["event_type"] for event in events] == [
        "USER_CONFIRMED_FILL",
        "PARTIAL_EXIT_CONFIRMED",
        "CLOSED",
    ]
    assert events[1]["quantity"] == 1.0
    assert events[2]["price"] == 110.0

    store.close()


def test_trade_events_returns_empty_for_unknown_trade(tmp_path):
    store = make_store(tmp_path)

    assert store.trade_events(999999) == []

    store.close()
