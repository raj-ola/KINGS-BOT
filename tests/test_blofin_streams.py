import asyncio
import json

import pytest

from kings.blofin_streams import BlofinStreamClient
import kings.blofin_streams as blofin_streams_module


def test_public_route_subscribes_to_allowed_order_books_only():
    client = BlofinStreamClient()
    assert client._url("public") == "wss://demo-trading-openapi.blofin.com/ws/public"
    assert client._topics("public") == [
        {"channel": "books", "instId": "NEAR-USDT"},
        {"channel": "books", "instId": "AAVE-USDT"},
    ]


def test_market_route_subscribes_to_allowed_tickers_only():
    client = BlofinStreamClient()
    assert client._url("market") == "wss://demo-trading-openapi.blofin.com/ws/public"
    assert client._topics("market") == [
        {"channel": "tickers", "instId": "NEAR-USDT"},
        {"channel": "tickers", "instId": "AAVE-USDT"},
    ]


def test_rejects_unknown_route():
    client = BlofinStreamClient()

    with pytest.raises(ValueError):
        client._url("private")


def test_publish_normalizes_orderbook_snapshot_for_local_sequence_validation():
    async def run():
        client = BlofinStreamClient()
        message = {
            "arg": {"channel": "books", "instId": "NEAR-USDT"},
            "action": "snapshot",
            "data": {
                "seqId": "12345",
                "prevSeqId": "0",
                "ts": "1700000000000",
                "bids": [["5.25", "100"]],
                "asks": [["5.26", "120"]],
            },
        }

        await client._publish("public", message)
        event = await client.get_event()

        assert event["provider"] == "BLOFIN"
        assert event["symbol"] == "NEARUSDT"
        assert event["stream"] == "books.NEAR-USDT"
        assert event["event_type"] == "depthUpdate"
        assert event["payload"]["U"] == 0
        assert event["payload"]["u"] == 12345
        assert event["payload"]["pu"] == 0
        assert event["payload"]["blofin_type"] == "snapshot"

    asyncio.run(run())


def test_publish_normalizes_orderbook_delta_and_last_price():
    async def run():
        client = BlofinStreamClient()
        client.orderbook_update_ids["AAVEUSDT"] = 199
        await client._publish("public", {
            "arg": {"channel": "books", "instId": "AAVE-USDT"},
            "action": "update",
            "data": {
                "seqId": "200",
                "prevSeqId": "199",
                "ts": "1700000000001",
                "bids": [["100", "2"]],
                "asks": [],
            },
        })
        await client._publish("market", {
            "arg": {"channel": "tickers", "instId": "AAVE-USDT"},
            "data": [{"instId": "AAVE-USDT", "last": "101.25", "ts": "1700000000002"}],
        })

        depth = await client.get_event()
        ticker = await client.get_event()
        assert depth["payload"]["U"] == 199
        assert depth["payload"]["u"] == 200
        assert depth["payload"]["pu"] == 199
        assert ticker["event_type"] == "priceUpdate"
        assert ticker["payload"]["p"] == "101.25"
        assert ticker["payload"]["E"] == 1700000000002

    asyncio.run(run())


def test_publish_rejects_symbols_outside_allowlist():
    async def run():
        client = BlofinStreamClient()
        await client._publish("market", {
            "arg": {"channel": "tickers", "instId": "BTC-USDT"},
            "data": [{"instId": "BTC-USDT", "last": "50000"}],
        })
        assert client.queue.empty()

    asyncio.run(run())


def test_queue_overflow_is_reported():
    async def run():
        client = BlofinStreamClient()
        client.queue = asyncio.Queue(maxsize=1)

        message = {
            "arg": {"channel": "tickers", "instId": "NEAR-USDT"},
            "data": [{"instId": "NEAR-USDT", "last": "5.25"}],
        }

        await client._publish("market", message)

        with pytest.raises(RuntimeError, match="queue overflow"):
            await client._publish("market", message)

        assert client.dropped_events == 1

    asyncio.run(run())


def test_health_reports_feed_state():
    client = BlofinStreamClient()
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

        monkeypatch.setattr(blofin_streams_module, "connect", fake_connect)
        monkeypatch.setattr(blofin_streams_module, "RECONNECT_MIN_SECONDS", 0.001)

        client = BlofinStreamClient()
        client.running = True
        task = asyncio.create_task(client._connection_loop("public"))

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
            assert all(url == "wss://demo-trading-openapi.blofin.com/ws/public" for url in calls)
            assert subscriptions[0] == {
                "op": "subscribe",
                "args": [
                    {"channel": "books", "instId": "NEAR-USDT"},
                    {"channel": "books", "instId": "AAVE-USDT"},
                ],
            }
        finally:
            client.running = False
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())
