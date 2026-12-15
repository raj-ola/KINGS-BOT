import asyncio

import pytest

from kings.binance_streams import BinanceStreamClient
import kings.binance_streams as binance_streams_module


def test_public_route_contains_only_order_book_streams():
    client = BinanceStreamClient()
    url = client._url("public")

    assert url.startswith("wss://fstream.binance.com/public/stream?")
    assert "nearusdt@depth@100ms" in url
    assert "aaveusdt@depth@100ms" in url
    assert "@aggTrade" not in url
    assert "btcusdt" not in url


def test_market_route_contains_expected_market_streams():
    client = BinanceStreamClient()
    url = client._url("market")

    assert url.startswith("wss://fstream.binance.com/market/stream?")
    for symbol in ("nearusdt", "aaveusdt"):
        assert f"{symbol}@aggTrade" in url
        assert f"{symbol}@markPrice@1s" in url
        assert f"{symbol}@forceOrder" in url
    assert "btcusdt" not in url


def test_rejects_unknown_route():
    client = BinanceStreamClient()

    with pytest.raises(ValueError):
        client._url("private")


def test_publish_accepts_allowed_symbol():
    async def run():
        client = BinanceStreamClient()
        message = {
            "stream": "nearusdt@aggTrade",
            "data": {
                "e": "aggTrade",
                "s": "NEARUSDT",
                "p": "5.25",
            },
        }

        await client._publish("market", message)
        event = await client.get_event()

        assert event["symbol"] == "NEARUSDT"
        assert event["event_type"] == "aggTrade"
        assert event["payload"]["p"] == "5.25"

    asyncio.run(run())


def test_publish_rejects_symbols_outside_allowlist():
    async def run():
        client = BinanceStreamClient()
        message = {
            "stream": "btcusdt@aggTrade",
            "data": {
                "e": "aggTrade",
                "s": "BTCUSDT",
            },
        }

        await client._publish("market", message)

        assert client.queue.empty()

    asyncio.run(run())


def test_liquidation_event_uses_nested_order_symbol():
    async def run():
        client = BinanceStreamClient()
        message = {
            "stream": "nearusdt@forceOrder",
            "data": {
                "e": "forceOrder",
                "o": {
                    "s": "NEARUSDT",
                    "S": "SELL",
                    "q": "100",
                    "ap": "5.20",
                },
            },
        }

        await client._publish("market", message)
        event = await client.get_event()

        assert event["symbol"] == "NEARUSDT"
        assert event["event_type"] == "forceOrder"

    asyncio.run(run())


def test_queue_overflow_is_reported():
    async def run():
        client = BinanceStreamClient()
        client.queue = asyncio.Queue(maxsize=1)

        message = {
            "stream": "nearusdt@aggTrade",
            "data": {
                "e": "aggTrade",
                "s": "NEARUSDT",
            },
        }

        await client._publish("market", message)

        with pytest.raises(RuntimeError, match="queue overflow"):
            await client._publish("market", message)

        assert client.dropped_events == 1

    asyncio.run(run())


def test_health_reports_feed_state():
    client = BinanceStreamClient()
    health = client.health()

    assert health["running"] is False
    assert health["symbols"] == ["NEARUSDT", "AAVEUSDT"]
    assert health["feeds"]["public"]["state"] == "STOPPED"
    assert health["feeds"]["market"]["state"] == "STOPPED"
    assert health["dropped_events"] == 0


def test_public_stream_reconnects_after_connection_drop(monkeypatch):
    class FakeWebSocket:
        def __init__(self, fail_once):
            self.fail_once = fail_once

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

        def fake_connect(url, **kwargs):
            calls.append(url)
            return FakeConnection(
                FakeWebSocket(fail_once=(len(calls) == 1))
            )

        monkeypatch.setattr(
            binance_streams_module,
            "connect",
            fake_connect,
        )
        monkeypatch.setattr(
            binance_streams_module,
            "RECONNECT_MIN_SECONDS",
            0.001,
        )

        client = BinanceStreamClient()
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
            assert all("/public/stream?" in url for url in calls)

        finally:
            client.running = False
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())
