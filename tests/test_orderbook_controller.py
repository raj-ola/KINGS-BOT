import asyncio
import time

from kings.models import SYMBOLS
from kings.orderbook import OrderBookManager
from kings.orderbook_controller import OrderBookController


class FakeStream:
    def __init__(self):
        self.started = False
        self.stopped = False

    async def start(self):
        self.started = True

    async def get_event(self):
        await asyncio.sleep(60)

    def health(self):
        return {"status": "FAKE"}

    async def stop(self):
        self.stopped = True


class FakeMarket:
    def __init__(self):
        self.closed = False

    async def depth_snapshot(self, symbol, limit=1000):
        await asyncio.sleep(60)

    async def close(self):
        self.closed = True


def make_synced_book(manager, symbol):
    book = manager.get(symbol)
    book.begin_sync()

    accepted = book.buffer_event({
        "s": symbol,
        "U": 99,
        "u": 101,
        "pu": 98,
        "b": [["100", "2"]],
        "a": [["101", "3"]],
    })
    assert accepted

    synced = book.load_snapshot({
        "lastUpdateId": 100,
        "bids": [["99", "1"]],
        "asks": [["102", "1"]],
    })
    assert synced
    assert book.state == "SYNCED"

    return book


def test_stale_monitor_invalidates_book_and_schedules_resync():
    async def scenario():
        manager = OrderBookManager()
        stream = FakeStream()
        market = FakeMarket()

        controller = OrderBookController(
            stream_client=stream,
            market_client=market,
            book_manager=manager,
            stale_after=0.1,
        )

        symbol = SYMBOLS[0]
        book = make_synced_book(manager, symbol)
        book.last_update_time = time.monotonic() - 1

        controller.running = True
        scheduled = []
        controller._schedule_resync = lambda value: scheduled.append(value)

        task = asyncio.create_task(controller._monitor_staleness())

        try:
            await asyncio.sleep(0.15)
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            controller.running = False

        assert book.state == "INVALID"
        assert "stale" in book.invalid_reason.lower()
        assert symbol in scheduled

    asyncio.run(scenario())


def test_stale_monitor_leaves_fresh_book_unchanged():
    async def scenario():
        manager = OrderBookManager()
        controller = OrderBookController(
            stream_client=FakeStream(),
            market_client=FakeMarket(),
            book_manager=manager,
            stale_after=1,
        )

        symbol = SYMBOLS[0]
        book = make_synced_book(manager, symbol)

        controller.running = True
        scheduled = []
        controller._schedule_resync = lambda value: scheduled.append(value)

        task = asyncio.create_task(controller._monitor_staleness())

        try:
            await asyncio.sleep(0.05)
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            controller.running = False

        assert book.state == "SYNCED"
        assert scheduled == []

    asyncio.run(scenario())


def test_controller_start_and_stop_clean_up_background_tasks():
    async def scenario():
        stream = FakeStream()
        market = FakeMarket()

        controller = OrderBookController(
            stream_client=stream,
            market_client=market,
            stale_after=1,
            startup_sync_timeout=0.01,
        )

        await controller.start()
        assert controller.startup_sync_timed_out
        assert not controller.startup_sync_complete

        monitor = controller.monitor_task

        assert stream.started
        assert monitor is not None
        assert not monitor.done()

        await controller.stop()

        assert monitor.done()
        assert controller.monitor_task is None
        assert controller.consumer_task is None
        assert controller.resync_tasks == {}
        assert stream.stopped
        assert market.closed
        assert not controller.running

        for symbol in SYMBOLS:
            assert controller.books.get(symbol).state == "INVALID"

    asyncio.run(scenario())

import pytest
import kings.binance_streams as binance_streams_module
import kings.orderbook_controller as controller_module
from kings.binance_streams import BinanceStreamClient


def test_stream_start_rolls_back_if_second_task_creation_fails(monkeypatch):
    async def scenario():
        client = BinanceStreamClient()
        original_create_task = asyncio.create_task
        created = []
        calls = 0

        def fail_second(coro, *, name=None, context=None):
            nonlocal calls
            calls += 1

            if calls == 2:
                coro.close()
                raise RuntimeError("Simulated second task failure.")

            # Python 3.10's asyncio.create_task does not accept the Python
            # 3.11+ ``context`` keyword. The test does not need to alter task
            # context, so keep the compatibility shim minimal.
            task = original_create_task(coro, name=name)
            created.append(task)
            return task

        monkeypatch.setattr(
            binance_streams_module.asyncio,
            "create_task",
            fail_second,
        )

        try:
            with pytest.raises(RuntimeError):
                await client.start()
        finally:
            monkeypatch.setattr(
                binance_streams_module.asyncio,
                "create_task",
                original_create_task,
            )

        assert not client.running
        assert client.tasks == []
        assert len(created) == 1
        assert created[0].done()
        assert all(
            state == "STOPPED"
            for state in client.connection_state.values()
        )

    asyncio.run(scenario())


def test_controller_start_rolls_back_if_monitor_creation_fails(monkeypatch):
    async def scenario():
        stream = FakeStream()
        market = FakeMarket()

        controller = OrderBookController(
            stream_client=stream,
            market_client=market,
        )

        original_create_task = asyncio.create_task
        created = []
        calls = 0

        def fail_second(coro, *, name=None, context=None):
            nonlocal calls
            calls += 1

            if calls == 2:
                coro.close()
                raise RuntimeError("Simulated monitor task failure.")

            # Python 3.10's asyncio.create_task does not accept the Python
            # 3.11+ ``context`` keyword. The test does not need to alter task
            # context, so keep the compatibility shim minimal.
            task = original_create_task(coro, name=name)
            created.append(task)
            return task

        monkeypatch.setattr(
            controller_module.asyncio,
            "create_task",
            fail_second,
        )

        try:
            with pytest.raises(RuntimeError):
                await controller.start()
        finally:
            monkeypatch.setattr(
                controller_module.asyncio,
                "create_task",
                original_create_task,
            )

        assert stream.started
        assert stream.stopped
        assert not controller.running
        assert controller.consumer_task is None
        assert controller.monitor_task is None
        assert controller.resync_tasks == {}
        assert len(created) == 1
        assert created[0].done()

    asyncio.run(scenario())


def test_resynchronise_retries_after_failed_cycle_without_new_depth_event(
    monkeypatch,
):
    class RecoveringMarket:
        def __init__(self):
            self.calls = 0
            self.controller = None

        async def depth_snapshot(self, symbol, limit=1000):
            self.calls += 1

            if self.calls == 1:
                raise RuntimeError("Simulated temporary snapshot failure.")

            book = self.controller.books.get(symbol)
            accepted = book.buffer_event({
                "s": symbol,
                "U": 99,
                "u": 101,
                "pu": 98,
                "b": [["100", "2"]],
                "a": [["101", "3"]],
            })
            assert accepted

            return {
                "lastUpdateId": 100,
                "bids": [["99", "1"]],
                "asks": [["102", "1"]],
            }

        async def close(self):
            pass

    async def scenario():
        monkeypatch.setattr(
            controller_module,
            "MAX_RESYNC_ATTEMPTS",
            1,
        )
        monkeypatch.setattr(
            controller_module,
            "RESYNC_RETRY_DELAY_SECONDS",
            0.001,
        )

        market = RecoveringMarket()
        controller = OrderBookController(
            stream_client=FakeStream(),
            market_client=market,
            startup_sync_timeout=0,
        )
        market.controller = controller
        controller.running = True

        symbol = SYMBOLS[0]

        try:
            # No new stream event schedules this recovery. The controller
            # must start its next retry cycle independently.
            await controller._resynchronise(symbol)

            book = controller.books.get(symbol)
            assert market.calls == 2
            assert controller.snapshot_attempts[symbol] == 2
            assert book.state == "SYNCED"
            assert controller.last_error[symbol] is None
        finally:
            controller.running = False

    asyncio.run(scenario())


def test_resynchronise_waits_for_delayed_snapshot_bridge(monkeypatch):
    class DelayedBridgeMarket:
        def __init__(self):
            self.controller = None
            self.calls = 0
            self.bridge_task = None

        async def depth_snapshot(self, symbol, limit=1000):
            self.calls += 1

            async def publish_bridge():
                await asyncio.sleep(0.02)
                accepted = self.controller.books.get(symbol).buffer_event({
                    "s": symbol,
                    "U": 99,
                    "u": 101,
                    "pu": 98,
                    "b": [["100", "2"]],
                    "a": [["101", "3"]],
                })
                assert accepted

            self.bridge_task = asyncio.create_task(publish_bridge())

            return {
                "lastUpdateId": 100,
                "bids": [["99", "1"]],
                "asks": [["102", "1"]],
            }

        async def close(self):
            pass

    async def scenario():
        monkeypatch.setattr(
            controller_module,
            "MAX_RESYNC_ATTEMPTS",
            1,
        )
        monkeypatch.setattr(
            controller_module,
            "SNAPSHOT_BRIDGE_WAIT_SECONDS",
            0.2,
        )
        monkeypatch.setattr(
            controller_module,
            "SNAPSHOT_BRIDGE_POLL_SECONDS",
            0.001,
        )

        market = DelayedBridgeMarket()
        controller = OrderBookController(
            stream_client=FakeStream(),
            market_client=market,
            startup_sync_timeout=0,
        )
        market.controller = controller
        controller.running = True

        symbol = SYMBOLS[0]

        try:
            await controller._resynchronise(symbol)

            book = controller.books.get(symbol)

            assert market.calls == 1
            assert book.state == "SYNCED"
            assert book.last_update_id == 101
            assert controller.snapshot_attempts[symbol] == 1
            assert controller.last_error[symbol] is None
            assert market.bridge_task.done()
        finally:
            controller.running = False
            if market.bridge_task is not None:
                await asyncio.gather(
                    market.bridge_task,
                    return_exceptions=True,
                )

    asyncio.run(scenario())
