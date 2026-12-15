import asyncio

import httpx
import pytest

import kings.market_data as market_data_module
from kings.market_data import BinanceFuturesClient


def make_client(handler):
    transport = httpx.MockTransport(handler)
    http_client = httpx.AsyncClient(transport=transport)
    return BinanceFuturesClient(client=http_client)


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
            json={"symbol": "NEARUSDT", "price": "2.50"},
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
                "lastUpdateId": 12345,
                "bids": [["2.50", "100"]],
                "asks": [["2.51", "120"]],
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

    assert snapshot["lastUpdateId"] == 12345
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
