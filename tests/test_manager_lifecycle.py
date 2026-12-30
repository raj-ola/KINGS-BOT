import asyncio

import kings.manager as manager_module
from kings.manager import KingsManager


class FakeOrderBook:
    def __init__(self, fail_start=False):
        self.fail_start = fail_start
        self.started = False
        self.stopped = False

    async def start(self):
        if self.fail_start:
            raise RuntimeError("Simulated WebSocket startup failure")
        self.started = True

    async def stop(self):
        self.stopped = True
        self.started = False

    def health(self):
        return {"running": self.started, "symbols": {}}


class FakeClient:
    def __init__(self):
        self.closed = False

    async def close(self):
        self.closed = True


class FakeStore:
    def __init__(self):
        self.closed = False

    def close(self):
        self.closed = True


def make_manager(monkeypatch, fail_start=False):
    manager = KingsManager.__new__(KingsManager)
    manager.client = FakeClient()
    manager.store = FakeStore()
    manager.last_scan = None
    manager._last_review_fingerprint = {}
    manager.orderbook = FakeOrderBook(fail_start)
    manager.orderbook_started = False
    manager.orderbook_start_error = None
    return manager


def test_manager_starts_orderbook_successfully(monkeypatch):
    manager = make_manager(monkeypatch)
    assert not hasattr(manager, "peir")

    result = asyncio.run(manager.start())

    assert result is True
    assert manager.orderbook.started is True
    assert manager.orderbook_started is True
    assert manager.orderbook_start_error is None


def test_manager_survives_orderbook_startup_failure(monkeypatch):
    manager = make_manager(monkeypatch, fail_start=True)

    result = asyncio.run(manager.start())

    assert result is False
    assert manager.orderbook_started is False
    assert "Simulated WebSocket startup failure" in manager.orderbook_start_error
    assert manager.orderbook_health()["startup_error"]


def test_manager_close_stops_orderbook_and_closes_resources(monkeypatch):
    manager = make_manager(monkeypatch)
    manager.orderbook_started = True

    asyncio.run(manager.close())

    assert manager.orderbook.stopped is True
    assert manager.orderbook_started is False
    assert manager.client.closed is True
    assert manager.store.closed is True


def test_manager_start_is_idempotent(monkeypatch):
    manager = make_manager(monkeypatch)
    assert not hasattr(manager, "peir")

    first = asyncio.run(manager.start())
    second = asyncio.run(manager.start())

    assert first is True
    assert second is True
    assert manager.orderbook.started is True
