import asyncio

import pytest

import kings.manager as manager_module
from kings.manager import KingsManager


class FakeClient:
    def __init__(self, price):
        self.price = price

    async def ticker(self, symbol):
        return self.price


class FakeStore:
    def __init__(self, trade, events=None):
        self.trade = trade
        self.events = events or []
        self.updated_best = []

    def trades(self, open_only=False):
        return [self.trade]

    def update_best(self, trade_id, best):
        self.updated_best.append((trade_id, best))

    def trade_events(self, trade_id):
        return self.events


def make_manager(trade, price, events=None):
    manager = KingsManager.__new__(KingsManager)
    manager.client = FakeClient(price)
    manager.store = FakeStore(trade, events)
    manager.last_scan = None
    manager._last_review_fingerprint = {}
    return manager


def make_trade(side="LONG"):
    return {
        "id": 101,
        "symbol": "NEARUSDT",
        "side": side,
        "entry_price": 100.0,
        "quantity": 5.0,
        "remaining_quantity": 3.0,
        "stop_price": 90.0 if side == "LONG" else 110.0,
        "targets": "[110.0, 120.0, 130.0]",
        "best_favourable": 120.0 if side == "LONG" else 80.0,
    }


def test_manager_reports_remaining_quantity_and_confirmed_partial_exit(monkeypatch):
    messages = []

    async def fake_notify(message):
        messages.append(message)
        return True

    monkeypatch.setattr(manager_module, "notify", fake_notify)

    events = [
        {
            "event_type": "USER_CONFIRMED_FILL",
            "price": 100.0,
            "quantity": 5.0,
        },
        {
            "event_type": "PARTIAL_EXIT_CONFIRMED",
            "price": 110.0,
            "quantity": 2.0,
        },
    ]

    manager = make_manager(make_trade(), 110.0, events)
    asyncio.run(manager._manage_open_trades())

    assert len(messages) == 1
    assert "Original quantity: 5" in messages[0]
    assert "Remaining quantity: 3" in messages[0]
    assert "Partial exit confirmed" in messages[0]
    assert "quantity 2.0" in messages[0]
    assert "Observed target crossings: TP1" in messages[0]


@pytest.mark.parametrize(
    "side,price,expected_best,expected_giveback,expected_action",
    [
        ("LONG", 110.0, 120.0, "10", "PROTECT PROFITS REVIEW"),
        ("SHORT", 90.0, 80.0, "10", "PROTECT PROFITS REVIEW"),
    ],
)
def test_manager_calculates_mfe_giveback_for_both_directions(
    monkeypatch,
    side,
    price,
    expected_best,
    expected_giveback,
    expected_action,
):
    messages = []

    async def fake_notify(message):
        messages.append(message)
        return True

    monkeypatch.setattr(manager_module, "notify", fake_notify)

    manager = make_manager(make_trade(side), price)
    asyncio.run(manager._manage_open_trades())

    assert manager.store.updated_best == [(101, expected_best)]
    assert len(messages) == 1
    assert f"Giveback: {expected_giveback}" in messages[0]
    assert "MFE surrendered: 50.0%" in messages[0]
    assert f"Decision: {expected_action}" in messages[0]


def test_manager_suppresses_identical_reviews_but_sends_changed_state(monkeypatch):
    messages = []

    async def fake_notify(message):
        messages.append(message)
        return True

    monkeypatch.setattr(manager_module, "notify", fake_notify)

    manager = make_manager(make_trade(), 110.0)

    asyncio.run(manager._manage_open_trades())
    asyncio.run(manager._manage_open_trades())

    assert len(messages) == 1

    manager.client.price = 105.0
    asyncio.run(manager._manage_open_trades())

    assert len(messages) == 2
    assert "URGENT PROFIT-PROTECTION REVIEW" in messages[1]


def test_manager_does_not_deduplicate_when_notification_fails(monkeypatch):
    attempts = []

    async def fake_notify(message):
        attempts.append(message)
        return False

    monkeypatch.setattr(manager_module, "notify", fake_notify)

    manager = make_manager(make_trade(), 110.0)

    asyncio.run(manager._manage_open_trades())
    asyncio.run(manager._manage_open_trades())

    assert len(attempts) == 2
    assert manager._last_review_fingerprint == {}
