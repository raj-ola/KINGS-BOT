from types import SimpleNamespace

import pytest

from kings.liquidity import assess_liquidity


def candidate(side="LONG", entry_low=99.8, entry_high=100.2):
    return SimpleNamespace(
        symbol="NEARUSDT",
        side=side,
        entry_low=entry_low,
        entry_high=entry_high,
    )


def book():
    return {
        "state": "SYNCED",
        "best_bid": 100.0,
        "best_ask": 100.1,
        "spread": 0.1,
        "spread_bps": 9.995,
        "last_update_age_seconds": 0.5,
    }


def depth(bid_quantity=150.0, ask_quantity=50.0):
    return {
        "bid_quantity": bid_quantity,
        "ask_quantity": ask_quantity,
        "bid_levels": 10,
        "ask_levels": 8,
    }


def test_long_is_supportive_when_visible_bid_liquidity_dominates():
    result = assess_liquidity(candidate("LONG"), book(), depth())

    assert result["status"] == "SUPPORTIVE"
    assert result["imbalance"] == 0.5
    assert result["entry_near_book"] is True


def test_long_is_conflicting_when_visible_ask_liquidity_dominates():
    result = assess_liquidity(
        candidate("LONG"),
        book(),
        depth(50.0, 150.0),
    )

    assert result["status"] == "CONFLICTING"
    assert result["imbalance"] == -0.5


def test_short_is_supportive_when_visible_ask_liquidity_dominates():
    result = assess_liquidity(
        candidate("SHORT"),
        book(),
        depth(50.0, 150.0),
    )

    assert result["status"] == "SUPPORTIVE"


def test_short_is_conflicting_when_visible_bid_liquidity_dominates():
    result = assess_liquidity(
        candidate("SHORT"),
        book(),
        depth(150.0, 50.0),
    )

    assert result["status"] == "CONFLICTING"


def test_entry_outside_measured_depth_range_is_neutral():
    result = assess_liquidity(
        candidate("LONG", 102.0, 102.5),
        book(),
        depth(),
    )

    assert result["status"] == "NEUTRAL"
    assert result["entry_near_book"] is False


def test_stale_book_is_unavailable():
    stale_book = book()
    stale_book["last_update_age_seconds"] = 8.0

    result = assess_liquidity(candidate(), stale_book, depth())

    assert result["status"] == "UNAVAILABLE"
    assert "stale" in result["reason"].lower()


def test_unsynchronised_book_is_unavailable():
    unsynchronised_book = book()
    unsynchronised_book["state"] = "INVALID"

    result = assess_liquidity(
        candidate(),
        unsynchronised_book,
        depth(),
    )

    assert result["status"] == "UNAVAILABLE"


def test_empty_visible_liquidity_is_unavailable():
    result = assess_liquidity(
        candidate(),
        book(),
        depth(0.0, 0.0),
    )

    assert result["status"] == "UNAVAILABLE"


def test_balanced_liquidity_is_neutral():
    result = assess_liquidity(
        candidate(),
        book(),
        depth(100.0, 95.0),
    )

    assert result["status"] == "NEUTRAL"


@pytest.mark.parametrize("side", ["BUY", "SELL", "UNKNOWN"])
def test_unsupported_candidate_direction_is_unavailable(side):
    result = assess_liquidity(candidate(side), book(), depth())

    assert result["status"] == "UNAVAILABLE"


def test_missing_book_is_unavailable():
    result = assess_liquidity(candidate(), None, depth())

    assert result["status"] == "UNAVAILABLE"


def test_invalid_spread_data_is_unavailable():
    invalid_book = book()
    invalid_book["spread_bps"] = float("nan")

    result = assess_liquidity(candidate(), invalid_book, depth())

    assert result["status"] == "UNAVAILABLE"
    assert "spread" in result["reason"].lower()
