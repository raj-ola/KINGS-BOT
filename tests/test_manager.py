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

def test_scan_handles_stale_signal_without_notification(monkeypatch):
    class Candidate:
        def to_dict(self):
            return {
                "symbol": "NEARUSDT",
                "side": "LONG",
                "method": "4H_DEMAND_FIRST_TOUCH",
            }

    candidate = Candidate()

    class ScanClient:
        async def candles_4h(self, symbol):
            return ["test-candle"]

        async def ticker(self, symbol):
            return 2.50

    class ScanOrderbook:
        def get_book(self, symbol):
            return None

        def get_depth(self, symbol, percent):
            return None

    class ScanStore:
        def __init__(self):
            self.observed_ids = None
            self.recorded = None

        def add_signal(self, candidate):
            return {
                "action": "STALE",
                "signal_id": 77,
                "revision": 3,
                "generation": 1,
                "lifecycle_status": "ACTIVE",
                "should_alert": False,
            }

        def mark_missing_signals_watching(
            self,
            symbol,
            observed_ids,
        ):
            self.observed_ids = set(observed_ids)
            return 0

        def recent_signals(self, limit=50):
            return []

        def record_run(self, status, summary, started):
            self.recorded = (status, summary, started)

    manager = KingsManager.__new__(KingsManager)
    manager.client = ScanClient()
    manager.store = ScanStore()
    manager.orderbook = ScanOrderbook()
    manager.last_scan = None
    manager._last_review_fingerprint = {}

    notifications = []
    lifecycle_calls = []

    async def fake_notify(*args, **kwargs):
        notifications.append(args)
        return True

    monkeypatch.setattr(manager_module, "notify", fake_notify)
    async def fake_lifecycle(symbol, price, summary):
        lifecycle_calls.append((symbol, price))

    async def fake_manage_open_trades():
        return None

    manager._notify_signal_outcome = fake_notify
    manager._update_opportunity_lifecycle = fake_lifecycle
    manager._manage_open_trades = fake_manage_open_trades

    monkeypatch.setattr(
        manager_module,
        "SYMBOLS",
        ("NEARUSDT",),
    )
    monkeypatch.setattr(
        manager_module,
        "analyze",
        lambda symbol, candles, price: ([candidate], {"test": True}),
    )
    monkeypatch.setattr(
        manager_module,
        "assess_liquidity",
        lambda candidate, book, depth: {
            "status": "UNAVAILABLE",
            "imbalance": None,
            "spread_bps": None,
            "reason": "Test only.",
        },
    )

    result = asyncio.run(manager.scan())

    assert result["status"] == "OK"
    assert result["stale_signals"] == 1

    assert result["new_signals"] == 0
    assert result["refreshed_signals"] == 0
    assert result["materially_updated_signals"] == 0
    assert result["reopened_signals"] == 0
    assert result["unchanged_signals"] == 0

    assert manager.store.observed_ids == {77}
    assert len(notifications) == 1
    assert "HOURLY OPPORTUNITY REVIEW" in notifications[0][0]
    assert lifecycle_calls == [("NEARUSDT", 2.50)]

    assert manager.store.recorded is not None
    assert manager.store.recorded[0] == "OK"
