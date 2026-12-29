import asyncio
import json

import pytest

from kings.bybit_streams import BybitStreamClient
import kings.bybit_streams as bybit_streams_module


def test_public_route_subscribes_to_allowed_order_books_only():
    client = BybitStreamClient()
    assert client._url("public") == "wss://stream.bybit.com/v5/public/linear"
    assert client._topics("public") == [
        "orderbook.200.NEARUSDT",
        "orderbook.200.AAVEUSDT",
    ]


def test_market_route_subscribes_to_allowed_tickers_only():
    client = BybitStreamClient()
    assert client._url("market") == "wss://stream.bybit.com/v5/public/linear"
    assert client._topics("market") == [
        "tickers.NEARUSDT",
        "tickers.AAVEUSDT",
    ]


def test_rejects_unknown_route():
    client = BybitStreamClient()

    with pytest.raises(ValueError):
        client._url("private")


def test_publish_normalizes_orderbook_snapshot_for_local_sequence_validation():
    async def run():
        client = BybitStreamClient()
        message = {
            "topic": "orderbook.200.NEARUSDT",
            "type": "snapshot",
            "ts": 1700000000000,
            "data": {
                "s": "NEARUSDT",
                "u": 12345,
                "b": [["5.25", "100"]],
                "a": [["5.26", "120"]],
            },
        }

        await client._publish("public", message)
        event = await client.get_event()

        assert event["provider"] == "BYBIT"
        assert event["symbol"] == "NEARUSDT"
        assert event["event_type"] == "depthUpdate"
        assert event["payload"]["U"] == 0
        assert event["payload"]["u"] == 12345
        assert event["payload"]["pu"] == 0

    asyncio.run(run())


def test_publish_normalizes_orderbook_delta_and_mark_price():
    async def run():
        client = BybitStreamClient()
        client.orderbook_update_ids["AAVEUSDT"] = 199
        await client._publish("public", {
            "topic": "orderbook.200.AAVEUSDT",
            "type": "delta",
            "ts": 1700000000001,
            "data": {
                "s": "AAVEUSDT",
                "u": 200,
                "b": [["100", "2"]],
                "a": [],
            },
        })
        await client._publish("market", {
            "topic": "tickers.AAVEUSDT",
            "type": "snapshot",
            "ts": 1700000000002,
            "data": {
                "symbol": "AAVEUSDT",
                "markPrice": "101.25",
                "lastPrice": "101.20",
            },
        })

        depth = await client.get_event()
        ticker = await client.get_event()
        assert depth["payload"]["U"] == 200
        assert depth["payload"]["u"] == 200
        assert depth["payload"]["pu"] == 199
        assert ticker["event_type"] == "markPriceUpdate"
        assert ticker["payload"]["p"] == "101.25"
        assert ticker["payload"]["E"] == 1700000000002

    asyncio.run(run())


def test_publish_rejects_symbols_outside_allowlist():
    async def run():
        client = BybitStreamClient()
        await client._publish("market", {
            "topic": "tickers.BTCUSDT",
            "type": "snapshot",
            "data": {
                "symbol": "BTCUSDT",
                "markPrice": "50000",
            },
        })
        assert client.queue.empty()

    asyncio.run(run())


def test_queue_overflow_is_reported():
    async def run():
        client = BybitStreamClient()
        client.queue = asyncio.Queue(maxsize=1)

        message = {
            "topic": "tickers.NEARUSDT",
            "type": "snapshot",
            "data": {
                "symbol": "NEARUSDT",
                "markPrice": "5.25",
            },
        }

        await client._publish("market", message)

        with pytest.raises(RuntimeError, match="queue overflow"):
            await client._publish("market", message)

        assert client.dropped_events == 1

    asyncio.run(run())


def test_health_reports_feed_state():
    client = BybitStreamClient()
    health = client.health()

    assert health["running"] is False
    assert health["symbols"] == ["NEARUSDT", "AAVEUSDT"]
    assert health["feeds"]["public"]["state"] == "STOPPED"
    assert health["feeds"]["market"]["state"] == "STOPPED"
    assert health["dropped_events"] == 0


def test_public_stream_reconnects_after_connection_drop(monkeypatch):
    class FakeWebSocket:
        def __init__(self, fail_once, sent):
            self.fail_once = fail_once
            self.sent = sent

        async def send(self, raw):
            self.sent.append(json.loads(raw))

        async def recv(self):
            if self.fail_once:
                self.fail_once = False
                raise OSError("Simulated WebSocket interruption.")

            await asyncio.Future()

    class FakeConnection:
        def __init__(self, websocket):
            self.websocket = websocket

        async def __aenter__(self):
            return self.websocket

        async def __aexit__(self, exc_type, exc, traceback):
            return False

    async def run():
        calls = []
        subscriptions = []

        def fake_connect(url, **kwargs):
            calls.append(url)
            return FakeConnection(
                FakeWebSocket(
                    fail_once=(len(calls) == 1),
                    sent=subscriptions,
                )
            )

        monkeypatch.setattr(
            bybit_streams_module,
            "connect",
            fake_connect,
        )
        monkeypatch.setattr(
            bybit_streams_module,
            "RECONNECT_MIN_SECONDS",
            0.001,
        )

        client = BybitStreamClient()
        client.running = True

        task = asyncio.create_task(
            client._connection_loop("public")
        )

        try:
            deadline = asyncio.get_running_loop().time() + 2

            while not (
                len(calls) >= 2
                and client.connection_state["public"] == "CONNECTED"
            ):
                if task.done():
                    await task

                if asyncio.get_running_loop().time() >= deadline:
                    raise AssertionError(
                        "Public stream did not reconnect within two seconds."
                    )

                await asyncio.sleep(0.005)

            assert len(calls) == 2
            assert client.reconnect_counts["public"] == 1
            assert client.connection_state["public"] == "CONNECTED"
            assert all(url == "wss://stream.bybit.com/v5/public/linear" for url in calls)
            assert subscriptions[0] == {
                "op": "subscribe",
                "args": [
                    "orderbook.200.NEARUSDT",
                    "orderbook.200.AAVEUSDT",
                ],
            }

        finally:
            client.running = False
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())
