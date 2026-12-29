import asyncio

import httpx
import pytest

import kings.market_data as market_data_module
from kings.market_data import BlofinFuturesClient


def make_client(handler):
    transport = httpx.MockTransport(handler)
    http_client = httpx.AsyncClient(transport=transport)
    return BlofinFuturesClient(client=http_client)


def test_ticker_retries_transient_connect_timeout(monkeypatch):
    calls = []
    delays = []

    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            raise httpx.ConnectTimeout(
                "simulated temporary timeout",
                request=request,
            )
        return httpx.Response(
            200,
            json={
                "code": "0",
                "msg": "success",
                "data": [{"instId": "NEAR-USDT", "last": "2.50"}],
            },
            request=request,
        )

    async def fake_sleep(delay):
        delays.append(delay)

    monkeypatch.setattr(market_data_module.asyncio, "sleep", fake_sleep)

    async def scenario():
        client = make_client(handler)
        try:
            return await client.ticker("NEARUSDT")
        finally:
            await client.close()

    price = asyncio.run(scenario())

    assert price == 2.50
    assert len(calls) == 2
    assert len(delays) == 1
    assert 0 < delays[0] <= market_data_module.REST_RETRY_BASE_SECONDS


def test_depth_snapshot_retries_transient_dns_network_error(monkeypatch):
    calls = []
    delays = []

    def handler(request):
        calls.append(request)
        if len(calls) < 3:
            raise httpx.ConnectError(
                "simulated DNS resolution failure",
                request=request,
            )
        return httpx.Response(
            200,
            json={
                "code": "0",
                "msg": "success",
                "data": [{
                    "bids": [["2.50", "100"]],
                    "asks": [["2.51", "120"]],
                    "ts": "1700000000000",
                }],
            },
            request=request,
        )

    async def fake_sleep(delay):
        delays.append(delay)

    monkeypatch.setattr(market_data_module.asyncio, "sleep", fake_sleep)

    async def scenario():
        client = make_client(handler)
        try:
            return await client.depth_snapshot("NEARUSDT")
        finally:
            await client.close()

    snapshot = asyncio.run(scenario())

    assert snapshot["lastUpdateId"] is None
    assert snapshot["timestamp"] == 1700000000000
    assert len(calls) == 3
    assert len(delays) == 2


def test_rest_retries_are_bounded_and_final_transport_error_propagates(
    monkeypatch,
):
    calls = []
    delays = []

    def handler(request):
        calls.append(request)
        raise httpx.ConnectTimeout(
            "simulated persistent outage",
            request=request,
        )

    async def fake_sleep(delay):
        delays.append(delay)

    monkeypatch.setattr(market_data_module.asyncio, "sleep", fake_sleep)

    async def scenario():
        client = make_client(handler)
        try:
            with pytest.raises(httpx.ConnectTimeout):
                await client.ticker("AAVEUSDT")
        finally:
            await client.close()

    asyncio.run(scenario())

    assert len(calls) == market_data_module.REST_MAX_ATTEMPTS
    assert len(delays) == market_data_module.REST_MAX_ATTEMPTS - 1


def test_http_400_is_not_retried(monkeypatch):
    calls = []
    delays = []

    def handler(request):
        calls.append(request)
        return httpx.Response(
            400,
            json={"code": -1100, "msg": "Invalid parameter"},
            request=request,
        )

    async def fake_sleep(delay):
        delays.append(delay)

    monkeypatch.setattr(market_data_module.asyncio, "sleep", fake_sleep)

    async def scenario():
        client = make_client(handler)
        try:
            with pytest.raises(httpx.HTTPStatusError):
                await client.ticker("NEARUSDT")
        finally:
            await client.close()

    asyncio.run(scenario())

    assert len(calls) == 1
    assert delays == []


def test_blofin_candle_rows_are_sorted_and_unconfirmed_candle_is_excluded(monkeypatch):
    day = market_data_module.DAY_MS
    now_ms = 10 * day
    monkeypatch.setattr(market_data_module.time, "time", lambda: now_ms / 1000)

    def handler(request):
        return httpx.Response(
            200,
            json={
                "code": "0",
                "msg": "success",
                "data": [
                    [str(9 * day), "4", "5", "3", "4.5", "20", "0", "0", "1"],
                    [str(8 * day), "3", "4", "2", "3.5", "10", "0", "0", "1"],
                    [str(10 * day), "5", "6", "4", "5.5", "30", "0", "0", "0"],
                ],
            },
            request=request,
        )

    async def scenario():
        client = make_client(handler)
        try:
            return await client.candles_interval("NEARUSDT", "1d", 30)
        finally:
            await client.close()

    candles = asyncio.run(scenario())

    assert [candle.open_time for candle in candles] == [8 * day, 9 * day]
    assert candles[-1].close == 4.5
    assert candles[-1].volume == 20


def test_three_day_context_uses_blofin_native_bar():
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(
            200,
            json={
                "code": "0",
                "msg": "success",
                "data": [["0", "3", "5", "2", "4", "10", "0", "0", "1"]],
            },
            request=request,
        )

    async def scenario():
        client = make_client(handler)
        try:
            return await client.candles_interval("NEARUSDT", "3d", 30)
        finally:
            await client.close()

    candles = asyncio.run(scenario())

    assert len(candles) == 1
    assert calls[0].url.params["instId"] == "NEAR-USDT"
    assert calls[0].url.params["bar"] == "3D"
