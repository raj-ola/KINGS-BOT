from kings.storage import Store


def make_trade(store):
    return store.add_trade({
        "symbol": "NEARUSDT",
        "side": "LONG",
        "entry_price": 100,
        "quantity": 5,
        "stop_price": 90,
        "targets": [110, 120, 130],
        "engine": "4H",
    })


def test_tp1_profit_then_remaining_quantity_at_breakeven_is_a_win(tmp_path):
    store = Store(tmp_path / "performance.sqlite3")
    try:
        trade_id = make_trade(store)
        store.event(trade_id, "TP1_PARTIAL_CONFIRMED", price=110, quantity=2)
        store.event(trade_id, "BREAKEVEN_STOP_CONFIRMED", price=100)
        trade = store.trades()[0]
        assert trade["outcome"] == "WIN"
        assert trade["realized_pnl"] == 20
        assert trade["remaining_quantity"] == 0
        stats = store.performance()
        assert stats["wins"] == 1
        assert stats["win_rate"] == 100
        assert stats["trade_outcomes"] == 1
    finally:
        store.close()


def test_partial_tp_quantities_accumulate_realized_pnl(tmp_path):
    store = Store(tmp_path / "partial.sqlite3")
    try:
        trade_id = make_trade(store)
        store.event(trade_id, "TP1_PARTIAL_CONFIRMED", price=110, quantity=2)
        row = store.trades(open_only=True)[0]
        assert row["remaining_quantity"] == 3
        assert row["realized_pnl"] == 20
        events = store.trade_events(trade_id)
        assert events[-1]["event_type"] == "TP1_PARTIAL_CONFIRMED"
        assert events[-1]["quantity"] == 2
    finally:
        store.close()


def test_sl_and_breakeven_are_classified_separately(tmp_path):
    store = Store(tmp_path / "classification.sqlite3")
    try:
        stopped = make_trade(store)
        breakeven = make_trade(store)
        store.event(stopped, "STRUCTURAL_SL_CONFIRMED", price=90)
        store.event(breakeven, "BREAKEVEN_STOP_CONFIRMED", price=100)
        rows = {row["id"]: row for row in store.trades()}
        assert rows[stopped]["outcome"] == "LOSS"
        assert rows[breakeven]["outcome"] == "BREAKEVEN"
        assert rows[stopped]["realized_pnl"] == -50
        stats = store.performance()
        assert stats["losses"] == 1
        assert stats["breakeven"] == 1
        assert stats["loss_count"] == 1
        assert stats["loss_rate"] == 50
        assert stats["breakeven_rate"] == 50
        assert stats["win_rate"] + stats["loss_rate"] + stats["breakeven_rate"] == 100
        assert stats["invalid_rate"] == 0
    finally:
        store.close()


def test_confirmed_outcome_and_pnl_survive_store_restart(tmp_path):
    path = tmp_path / "restart.sqlite3"
    store = Store(path)
    trade_id = make_trade(store)
    store.event(trade_id, "TP1_PARTIAL_CONFIRMED", price=110, quantity=2)
    store.close()

    reopened = Store(path)
    try:
        reopened.event(trade_id, "BREAKEVEN_STOP_CONFIRMED", price=100)
        row = reopened.trades()[0]
        assert row["outcome"] == "WIN"
        assert row["realized_pnl"] == 20
        assert [event["event_type"] for event in reopened.trade_events(trade_id)] == [
            "USER_CONFIRMED_FILL",
            "TP1_PARTIAL_CONFIRMED",
            "BREAKEVEN_STOP_CONFIRMED",
        ]
    finally:
        reopened.close()


def test_successful_notification_dedupe_survives_store_restart(tmp_path):
    path = tmp_path / "notification.sqlite3"
    store = Store(path)
    assert store.claim_notification("signal:7:1:1:CREATED") is True
    store.complete_notification("signal:7:1:1:CREATED", True)
    store.close()

    reopened = Store(path)
    try:
        assert reopened.claim_notification("signal:7:1:1:CREATED") is False
        assert reopened.claim_notification("signal:7:1:2:MATERIALLY_UPDATED") is True
    finally:
        reopened.close()


def test_performance_rates_include_persisted_invalid_opportunities(tmp_path):
    store = Store(tmp_path / "invalid-rate.sqlite3")
    try:
        trade_id = make_trade(store)
        store.event(trade_id, "TP1_CONFIRMED", price=110)
        store.db.execute(
            "INSERT INTO signals (signal_key,symbol,side,method,status,payload,created_at,"
            "lifecycle_status,revision,generation) VALUES(?,?,?,?,?,?,?,?,?,?)",
            ("invalid-test", "AAVEUSDT", "SHORT", "4H_TEST", "INVALIDATED", "{}", "2026-12-15T00:00:00+00:00", "INVALIDATED", 1, 1),
        )
        store.db.commit()
        stats = store.performance()
        assert stats["trades"] == 1
        assert stats["opportunities"] == 2
        assert stats["resolved_outcomes"] == 1
        assert stats["trade_outcomes"] == 1
        assert stats["win_rate"] == 100
        assert stats["loss_rate"] == 0
        assert stats["invalid_rate"] == 50
        assert stats["by"]["symbol"]["AAVEUSDT"]["win_rate"] is None
        assert stats["by"]["symbol"]["AAVEUSDT"]["invalid_rate"] == 100
        assert stats["by"]["symbol"]["NEARUSDT"]["wins"] == 1
        assert stats["by"]["engine"]["4H"]["wins"] == 1
    finally:
        store.close()


def test_invalid_opportunities_do_not_create_trade_win_or_loss_rates(tmp_path):
    store = Store(tmp_path / "invalid-only-rates.sqlite3")
    try:
        store.db.execute(
            "INSERT INTO signals (signal_key,symbol,side,method,status,payload,created_at,"
            "lifecycle_status,revision,generation) VALUES(?,?,?,?,?,?,?,?,?,?)",
            ("expired-only", "NEARUSDT", "LONG", "4H_TEST", "EXPIRED", "{}",
             "2026-12-15T00:00:00+00:00", "EXPIRED", 1, 1),
        )
        store.db.commit()
        stats = store.performance()
        assert stats["trade_outcomes"] == 0
        assert stats["resolved_outcomes"] == 0
        assert stats["opportunities"] == 1
        assert stats["win_rate"] is None
        assert stats["loss_rate"] is None
        assert stats["invalid_rate"] == 100
    finally:
        store.close()


def test_signal_to_confirmed_trade_outcome_round_trip_keeps_engine(tmp_path):
    store = Store(tmp_path / "round-trip.sqlite3")
    try:
        cursor = store.db.execute(
            "INSERT INTO signals (signal_key,symbol,side,method,status,payload,created_at) "
            "VALUES(?,?,?,?,?,?,?)",
            ("round-trip", "AAVEUSDT", "SHORT", "SWING_1D", "ACTIONABLE_SIGNAL",
             '{"engine":"SWING"}', "2026-12-15T00:00:00+00:00"),
        )
        signal_id = cursor.lastrowid
        trade_id = store.add_trade({
            "symbol": "AAVEUSDT", "side": "SHORT", "entry_price": 100,
            "quantity": 2, "stop_price": 110, "targets": [90],
            "source_signal_id": signal_id,
        })
        store.event(trade_id, "TP1_CONFIRMED", price=90)
        trade = store.trades()[0]
        assert trade["source_signal_id"] == signal_id
        assert trade["engine"] == "SWING"
        assert trade["outcome"] == "WIN"
        assert store.performance()["by"]["engine"]["SWING"]["wins"] == 1
    finally:
        store.close()


def test_performance_exposes_confirmed_accounting_counts(tmp_path):
    store = Store(tmp_path / "accounting-counts.sqlite3")
    try:
        trade_id = make_trade(store)
        store.event(trade_id, "TP1_PARTIAL_CONFIRMED", price=110, quantity=2)
        stats = store.performance()
        assert stats["confirmed_trades"] == 1
        assert stats["open_positions"] == 1
        assert stats["closed_positions"] == 0
        assert stats["partial_exits"] == 1
        assert stats["realized_gross_pnl"] == 20
    finally:
        store.close()
