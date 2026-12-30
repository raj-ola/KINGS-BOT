from datetime import datetime, timezone

import httpx
import pytest

from kings.integrations.providers import (
    BlockmetricClient,
    ProviderError,
    normalize_blockmetric_summary,
)
from kings.manager import KingsManager, _liquidation_context_score


@pytest.mark.asyncio
async def test_blockmetric_uses_bearer_header_and_markets_path():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("Authorization")
        return httpx.Response(200, json={"data": []})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    adapter = BlockmetricClient("secret-value", client)
    result = await adapter.markets()
    assert result == {"data": []}
    assert seen["url"] == "https://api.blockmetric.io/v1/markets"
    assert seen["auth"] == "Bearer secret-value"
    await client.aclose()


@pytest.mark.asyncio
async def test_blockmetric_keyless_mode_is_explicit():
    seen = {}

    def handler(request):
        seen.update(dict(request.headers))
        return httpx.Response(200, json={"data": []})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    adapter = BlockmetricClient("", client)
    await adapter.markets()
    assert seen.get("x-blockmetric-access") == "public"
    assert "authorization" not in seen
    await client.aclose()


def test_blockmetric_summary_normalizes_documented_coin_filtered_schema():
    stamp = datetime.now(timezone.utc).isoformat()
    payload = {
        "data": {"longUsd": 120000, "shortUsd": 80000, "updatedAt": stamp},
        "meta": {"attribution": {"text": "Data by Blockmetric"},
                 "license": {"commercial": True}},
    }
    result = normalize_blockmetric_summary(payload, symbol="NEARUSDT")
    assert result["long_liquidation_usd"] == 120000
    assert result["short_liquidation_usd"] == 80000
    assert result["attribution"] == "Data by Blockmetric"


def test_blockmetric_summary_rejects_stale_and_unknown_symbol():
    with pytest.raises(ValueError):
        normalize_blockmetric_summary({"data": {}}, symbol="BTCUSDT")
    with pytest.raises(ValueError):
        normalize_blockmetric_summary({
            "data": {"longUsd": 1, "shortUsd": 2,
                      "updatedAt": "2020-01-01T00:00:00Z"}},
            symbol="NEARUSDT")


@pytest.mark.asyncio
async def test_blockmetric_coin_filter_is_allowlisted_and_sent_to_api():
    requests = []

    async def handler(request):
        requests.append(request)
        return httpx.Response(200, json={"data": {}, "meta": {}})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    adapter = BlockmetricClient("test-key", client)
    try:
        await adapter.liquidation_summary(hours=24, coin="NEAR")
        assert requests[0].url.params["coin"] == "NEAR"
        with pytest.raises(ValueError):
            await adapter.liquidation_summary(hours=24, coin="BTC")
    finally:
        await client.aclose()


@pytest.mark.asyncio
async def test_manager_external_context_validates_blockmetric_coin_summary():
    class FakeBlockmetric:
        async def liquidation_summary(self, hours=24, coin=None):
            assert hours == 24
            assert coin == "AAVE"
            return {
                "data": {"longUsd": 150000, "shortUsd": 60000,
                         "updatedAt": datetime.now(timezone.utc).isoformat()},
                "meta": {},
            }

    manager = KingsManager.__new__(KingsManager)
    manager.blockmetric = FakeBlockmetric()
    result = await manager._external_market_context("AAVEUSDT")
    assert result["sources"]["blockmetric"]["status"] == "RESPONSE_VALIDATED"
    assert result["sources"]["blockmetric"]["data"]["long_liquidation_usd"] == 150000


@pytest.mark.asyncio
async def test_manager_external_context_is_empty_when_blockmetric_is_not_configured():
    manager = KingsManager.__new__(KingsManager)
    result = await manager._external_market_context("NEARUSDT")
    assert result["sources"] == {}


def test_blockmetric_provider_errors_are_safe():
    async def handler(_request):
        return httpx.Response(503, json={"error": "offline"})

    async def run():
        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        adapter = BlockmetricClient("test-key", client)
        try:
            with pytest.raises(ProviderError):
                await adapter.markets()
        finally:
            await client.aclose()

    import asyncio
    asyncio.run(run())


def test_liquidation_context_is_bounded_and_requires_meaningful_volume():
    assert _liquidation_context_score(
        "SHORT", {"long_liquidation_usd": 200000,
                  "short_liquidation_usd": 50000})["score_adjustment"] == 2
    assert _liquidation_context_score(
        "LONG", {"long_liquidation_usd": 20000,
                  "short_liquidation_usd": 10000})["score_adjustment"] == 0


def test_liquidation_context_rejects_non_finite_totals():
    result = _liquidation_context_score("LONG", {
        "long_liquidation_usd": float("nan"),
        "short_liquidation_usd": 200000,
    })
    assert result["score_adjustment"] == 0
    assert result["status"] == "INVALID_OR_INSUFFICIENT_LIQUIDATION_VOLUME"
