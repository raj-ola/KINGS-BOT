from kings.orderbook import LocalOrderBook, OrderBookManager


def snapshot(update_id=100):
    return {
        "lastUpdateId": update_id,
        "bids": [["100", "5"], ["99", "3"]],
        "asks": [["101", "4"], ["102", "2"]],
    }


def event(first, final, previous, bids=None, asks=None):
    return {
        "s": "NEARUSDT",
        "U": first,
        "u": final,
        "pu": previous,
        "b": bids or [],
        "a": asks or [],
    }


def test_symbol_isolation():
    manager = OrderBookManager()
    assert manager.get("NEARUSDT").symbol == "NEARUSDT"
    assert manager.get("AAVEUSDT").symbol == "AAVEUSDT"

    try:
        manager.get("BTCUSDT")
        assert False
    except ValueError:
        pass


def test_snapshot_bridge_synchronises_book():
    book = LocalOrderBook("NEARUSDT")
    book.buffer_event(event(99, 101, 98, [["100", "6"]]))

    assert book.load_snapshot(snapshot()) is True
    assert book.state == "SYNCED"
    assert book.last_update_id == 101
    assert book.bids[100.0] == 6.0


def test_continuous_update_is_applied():
    book = LocalOrderBook("NEARUSDT")
    book.buffer_event(event(99, 101, 98))
    assert book.load_snapshot(snapshot())

    assert book.apply_event(event(102, 103, 101, [["100", "8"]]))
    assert book.last_update_id == 103
    assert book.bids[100.0] == 8.0


def test_zero_quantity_removes_price_level():
    book = LocalOrderBook("NEARUSDT")
    book.buffer_event(event(99, 101, 98))
    assert book.load_snapshot(snapshot())

    assert book.apply_event(event(102, 103, 101, [["100", "0"]]))
    assert 100.0 not in book.bids


def test_sequence_gap_invalidates_book():
    book = LocalOrderBook("NEARUSDT")
    book.buffer_event(event(99, 101, 98))
    assert book.load_snapshot(snapshot())

    assert book.apply_event(event(105, 106, 104)) is False
    assert book.state == "INVALID"
    assert book.last_update_id is None
    assert not book.bids


def test_unsynchronised_depth_is_rejected():
    book = LocalOrderBook("NEARUSDT")

    try:
        book.depth()
        assert False
    except RuntimeError:
        pass


def test_crossed_snapshot_is_rejected():
    book = LocalOrderBook("NEARUSDT")
    book.buffer_event(event(99, 101, 98))

    crossed = {
        "lastUpdateId": 100,
        "bids": [["102", "5"]],
        "asks": [["101", "4"]],
    }

    assert book.load_snapshot(crossed) is False
    assert book.state == "INVALID"


def test_spread_and_depth_calculations():
    book = LocalOrderBook("NEARUSDT")
    book.buffer_event(event(99, 101, 98))
    assert book.load_snapshot(snapshot())

    assert book.best_bid() == 100.0
    assert book.best_ask() == 101.0
    assert book.spread() == 1.0

    result = book.depth(percent=2)
    assert result["bid_quantity"] == 8.0
    assert result["ask_quantity"] == 6.0


def test_manager_health_lists_both_symbols():
    manager = OrderBookManager()
    health = manager.health()

    assert set(health) == {"NEARUSDT", "AAVEUSDT"}
    assert health["NEARUSDT"]["state"] == "SYNCING"
    assert health["AAVEUSDT"]["state"] == "SYNCING"


def test_usdm_futures_snapshot_bridge_includes_last_update_id():
    book = LocalOrderBook("NEARUSDT")
    book.buffer_event(event(99, 100, 98, bids=[["100", "7"]]))

    assert book.load_snapshot(snapshot(update_id=100)) is True
    assert book.state == "SYNCED"
    assert book.last_update_id == 100
    assert book.bids[100.0] == 7.0


def test_usdm_futures_snapshot_bridge_rejects_nonoverlap_even_when_pu_matches():
    book = LocalOrderBook("NEARUSDT")
    book.buffer_event(event(101, 101, 100, bids=[["100", "7"]]))

    assert book.load_snapshot(snapshot(update_id=100)) is False
    assert book.state == "SYNCING"
    assert book.last_update_id == 100


def test_blofin_stream_snapshot_replaces_existing_levels():
    book = LocalOrderBook("NEARUSDT")
    first = {
        "s": "NEARUSDT",
        "u": 200,
        "b": [["100", "5"], ["99", "3"]],
        "a": [["101", "4"]],
        "blofin_type": "snapshot",
    }
    second = {
        "s": "NEARUSDT",
        "u": 201,
        "b": [["100", "6"]],
        "a": [["101", "2"]],
        "blofin_type": "snapshot",
    }

    assert book.load_stream_snapshot(first)
    assert book.load_stream_snapshot(second)
    assert book.last_update_id == 201
    assert book.bids == {100.0: 6.0}
    assert book.asks == {101.0: 2.0}
