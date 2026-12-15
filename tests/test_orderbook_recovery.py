from kings.orderbook import LocalOrderBook


def make_event(first, final, previous):
    return {
        "s": "NEARUSDT",
        "U": first,
        "u": final,
        "pu": previous,
        "b": [["100", "5"]],
        "a": [["101", "4"]],
    }


def make_snapshot():
    return {
        "lastUpdateId": 100,
        "bids": [["100", "3"]],
        "asks": [["101", "2"]],
    }


def test_begin_sync_reopens_buffering_after_invalidation():
    book = LocalOrderBook("NEARUSDT")
    book.invalidate("Test sequence gap.")

    book.begin_sync()

    assert book.state == "SYNCING"
    assert book.buffer_event(make_event(101, 102, 100))
    assert len(book.buffer) == 1


def test_recovery_snapshot_can_resynchronise_after_gap():
    book = LocalOrderBook("NEARUSDT")
    book.buffer_event(make_event(99, 101, 98))
    assert book.load_snapshot(make_snapshot())

    assert not book.apply_event(make_event(105, 106, 104))
    assert book.state == "INVALID"

    book.begin_sync()
    assert book.buffer_event(make_event(99, 102, 98))

    assert book.load_snapshot(make_snapshot())
    assert book.state == "SYNCED"
    assert book.last_update_id == 102


def test_begin_sync_clears_old_book_levels():
    book = LocalOrderBook("NEARUSDT")
    book.buffer_event(make_event(99, 101, 98))
    assert book.load_snapshot(make_snapshot())

    book.begin_sync()

    assert book.state == "SYNCING"
    assert not book.bids
    assert not book.asks
    assert book.last_update_id is None
