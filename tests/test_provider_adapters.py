import httpx
import pytest

from kings.integrations.providers import BlockmetricClient, BingXSwapClient, ProviderError


@pytest.mark.asyncio
async def test_blockmetric_uses_bearer_header_and_markets_path():
    seen = {}
    def handler(request):
        seen['url'] = str(request.url)
        seen['auth'] = request.headers.get('Authorization')
        return httpx.Response(200, json={'data': []})
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    adapter = BlockmetricClient('secret-value', client)
    result = await adapter.markets()
    assert result == {'data': []}
    assert seen['url'] == 'https://api.blockmetric.io/v1/markets'
    assert seen['auth'] == 'Bearer secret-value'
    await client.aclose()


@pytest.mark.asyncio
async def test_blockmetric_keyless_mode_is_explicit():
    seen = {}
    def handler(request):
        seen.update(dict(request.headers))
        return httpx.Response(200, json={'data': []})
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    adapter = BlockmetricClient('', client)
    await adapter.markets()
    assert seen.get('x-blockmetric-access') == 'public'
    assert 'authorization' not in seen
    await client.aclose()


@pytest.mark.asyncio
async def test_bingx_symbol_mapping_and_success_envelope():
    seen = {}
    def handler(request):
        seen['url'] = str(request.url)
        return httpx.Response(200, json={'code': 0, 'msg': '', 'data': {'price': '5.2'}})
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    adapter = BingXSwapClient(client)
    payload = await adapter.ticker('NEARUSDT')
    assert payload['data']['price'] == '5.2'
    assert 'symbol=NEAR-USDT' in seen['url']
    await client.aclose()


@pytest.mark.asyncio
async def test_bingx_rejects_symbols_outside_kings_scope_before_request():
    client = httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={'code': 0})))
    adapter = BingXSwapClient(client)
    with pytest.raises(ValueError, match='not permitted'):
        await adapter.ticker('BTCUSDT')
    await client.aclose()


@pytest.mark.asyncio
async def test_bingx_rejects_nonzero_exchange_code():
    client = httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={'code': 100001, 'msg': 'bad'})))
    adapter = BingXSwapClient(client)
    with pytest.raises(ProviderError):
        await adapter.ticker('AAVEUSDT')
    await client.aclose()


def test_bingx_interval_validation():
    with pytest.raises(ValueError):
        BingXSwapClient._symbol('BTCUSDT')


from kings.manager import _funding_context_score


def test_funding_context_is_small_and_contrarian():
    import time
    stamp = int(time.time() * 1000)
    positive = {"data": {"symbol": "NEAR-USDT", "updateTime": stamp, "lastFundingRate": "0.001"}}
    negative = {"data": {"symbol": "NEAR-USDT", "updateTime": stamp, "fundingRate": "-0.001"}}
    assert _funding_context_score("SHORT", positive, 0.0005, expected_symbol="NEARUSDT")["score_adjustment"] == 3
    assert _funding_context_score("LONG", positive, 0.0005, expected_symbol="NEARUSDT")["score_adjustment"] == -3
    assert _funding_context_score("LONG", negative, 0.0005, expected_symbol="NEARUSDT")["score_adjustment"] == 3
    assert _funding_context_score("SHORT", negative, 0.0005, expected_symbol="NEARUSDT")["score_adjustment"] == -3


def test_funding_context_fails_neutral_on_missing_or_invalid_data():
    import time
    stamp = int(time.time() * 1000)
    assert _funding_context_score("LONG", {"data": {}}, 0.0005)["score_adjustment"] == 0
    data = {"symbol": "NEAR-USDT", "updateTime": stamp, "lastFundingRate": "bad"}
    assert _funding_context_score("LONG", {"data": data}, 0.0005, expected_symbol="NEARUSDT")["score_adjustment"] == 0
    data["lastFundingRate"] = "1"
    assert _funding_context_score("LONG", {"data": data}, 0.0005, expected_symbol="NEARUSDT")["score_adjustment"] == 0
    data["lastFundingRate"] = "0.001"
    data["updateTime"] = stamp - 900000
    assert _funding_context_score("LONG", {"data": data}, 0.0005, expected_symbol="NEARUSDT")["status"] == "STALE_SOURCE_DATA"


def test_bingx_funding_rate_remains_valid_through_its_scheduled_interval():
    import time
    now_ms = int(time.time() * 1000)
    data = {
        "symbol": "NEAR-USDT",
        "updateTime": now_ms - 60 * 60 * 1000,
        "nextFundingTime": now_ms + 60 * 60 * 1000,
        "fundingIntervalHours": 8,
        "lastFundingRate": "0.001",
    }
    result = _funding_context_score(
        "SHORT", {"data": data}, 0.0005, expected_symbol="NEARUSDT",
    )
    assert result["status"] == "POSITIVE_FUNDING_CROWDING"
    assert result["score_adjustment"] == 3


def test_bingx_funding_rate_is_stale_after_scheduled_settlement_window():
    import time
    now_ms = int(time.time() * 1000)
    data = {
        "symbol": "NEAR-USDT",
        "updateTime": now_ms - 10 * 60 * 60 * 1000,
        "nextFundingTime": now_ms - 60 * 60 * 1000,
        "fundingIntervalHours": 8,
        "lastFundingRate": "0.001",
    }
    result = _funding_context_score(
        "SHORT", {"data": data}, 0.0005, expected_symbol="NEARUSDT",
    )
    assert result["status"] == "STALE_SOURCE_DATA"
    assert result["score_adjustment"] == 0


def test_funding_context_rejects_symbol_mismatch_and_missing_timestamp():
    data = {"symbol": "BTC-USDT", "updateTime": 1900000000000, "lastFundingRate": "0.001"}
    assert _funding_context_score("SHORT", {"data": data}, 0.0005, expected_symbol="NEARUSDT")["status"] == "SYMBOL_MISMATCH"
    data = {"symbol": "NEAR-USDT", "lastFundingRate": "0.001"}
    assert _funding_context_score("SHORT", {"data": data}, 0.0005, expected_symbol="NEARUSDT")["status"] == "MISSING_SOURCE_TIMESTAMP"


@pytest.mark.asyncio
async def test_manager_external_context_keeps_provider_errors_isolated():
    from kings.manager import KingsManager

    class BrokenBingX:
        async def premium_index(self, symbol):
            raise RuntimeError("offline")
        async def open_interest(self, symbol):
            import time
            return {"code": 0, "data": {"symbol": "NEAR-USDT", "openInterest": "1", "time": int(time.time() * 1000)}}

    manager = KingsManager.__new__(KingsManager)
    manager.bingx = BrokenBingX()
    result = await manager._external_market_context("NEARUSDT", {"data": []})
    assert result["sources"]["bingx"]["status"] == "UNAVAILABLE"
    assert result["sources"]["blockmetric"]["status"] == "DISABLED"
    assert result["scoring_effect"] == "CORROBORATION_ONLY_NOT_A_SIGNAL_TRIGGER"


def test_blockmetric_summary_normalizes_documented_coin_filtered_schema():
    from datetime import datetime, timezone
    from kings.integrations.providers import normalize_blockmetric_summary
    stamp = datetime.now(timezone.utc).isoformat()
    payload = {"data": {"longUsd": 120000, "shortUsd": 80000, "updatedAt": stamp},
               "meta": {"attribution": {"text": "Data by Blockmetric"}, "license": {"commercial": True}}}
    result = normalize_blockmetric_summary(payload, symbol="NEARUSDT")
    assert result["long_liquidation_usd"] == 120000
    assert result["short_liquidation_usd"] == 80000
    assert result["attribution"] == "Data by Blockmetric"


def test_blockmetric_summary_rejects_stale_and_unknown_symbol():
    from kings.integrations.providers import normalize_blockmetric_summary
    with pytest.raises(ValueError):
        normalize_blockmetric_summary({"data": {}}, symbol="BTCUSDT")
    with pytest.raises(ValueError):
        normalize_blockmetric_summary({"data": {"longUsd": 1, "shortUsd": 2,
            "updatedAt": "2020-01-01T00:00:00Z"}}, symbol="NEARUSDT")


def test_blockmetric_summary_accepts_oldest_event_when_full_window_coverage_is_current():
    from datetime import datetime, timedelta, timezone
    from kings.integrations.providers import normalize_blockmetric_summary

    now = datetime.now(timezone.utc)
    payload = {
        "data": {
            "hours": 24,
            "count": 65,
            "longUsd": 120000,
            "shortUsd": 80000,
            "updatedAt": (now - timedelta(minutes=82)).isoformat(),
            "coveredSince": (now - timedelta(days=30)).isoformat(),
            "offlineMinutes": None,
            "series": [{
                "t": now.replace(minute=0, second=0, microsecond=0).isoformat(),
                "longUsd": 0,
                "shortUsd": 0,
            }],
        },
        "meta": {},
    }

    result = normalize_blockmetric_summary(payload, symbol="AAVEUSDT")

    assert result["freshness_basis"] == "CURRENT_24H_COVERAGE"
    assert result["event_age_seconds"] > 900
    assert result["coverage_age_seconds"] <= 3600
    assert result["long_liquidation_usd"] == 120000


def test_blockmetric_summary_rejects_stale_event_without_current_coverage():
    from datetime import datetime, timedelta, timezone
    from kings.integrations.providers import normalize_blockmetric_summary

    now = datetime.now(timezone.utc)
    payload = {
        "data": {
            "hours": 24,
            "count": 65,
            "longUsd": 120000,
            "shortUsd": 80000,
            "updatedAt": (now - timedelta(minutes=82)).isoformat(),
            "coveredSince": (now - timedelta(days=30)).isoformat(),
            "offlineMinutes": 12,
            "series": [{
                "t": now.replace(minute=0, second=0, microsecond=0).isoformat(),
                "longUsd": 0,
                "shortUsd": 0,
            }],
        },
        "meta": {},
    }

    with pytest.raises(ValueError, match="stale or lacks current window coverage"):
        normalize_blockmetric_summary(payload, symbol="AAVEUSDT")


def test_blockmetric_summary_rejects_malformed_offline_minutes():
    from datetime import datetime, timedelta, timezone
    from kings.integrations.providers import normalize_blockmetric_summary

    now = datetime.now(timezone.utc)
    payload = {
        "data": {
            "hours": 24,
            "count": 65,
            "longUsd": 120000,
            "shortUsd": 80000,
            "updatedAt": (now - timedelta(minutes=82)).isoformat(),
            "coveredSince": (now - timedelta(days=30)).isoformat(),
            "offlineMinutes": 0.5,
            "series": [{
                "t": now.replace(minute=0, second=0, microsecond=0).isoformat(),
                "longUsd": 0,
                "shortUsd": 0,
            }],
        },
        "meta": {},
    }

    with pytest.raises(ValueError, match="stale or lacks current window coverage"):
        normalize_blockmetric_summary(payload, symbol="AAVEUSDT")


def test_blockmetric_summary_accepts_empty_window_with_current_coverage():
    from datetime import datetime, timedelta, timezone
    from kings.integrations.providers import normalize_blockmetric_summary

    now = datetime.now(timezone.utc)
    payload = {
        "data": {
            "hours": 24,
            "count": 0,
            "longUsd": 0,
            "shortUsd": 0,
            "updatedAt": None,
            "coveredSince": (now - timedelta(days=30)).isoformat(),
            "offlineMinutes": None,
            "series": [{
                "t": now.replace(minute=0, second=0, microsecond=0).isoformat(),
                "longUsd": 0,
                "shortUsd": 0,
            }],
        },
        "meta": {},
    }

    result = normalize_blockmetric_summary(payload, symbol="AAVEUSDT")

    assert result["updated_at"] is None
    assert result["event_age_seconds"] is None
    assert result["freshness_basis"] == "CURRENT_24H_COVERAGE"
    assert result["long_liquidation_usd"] == 0






def test_liquidation_context_is_bounded_and_requires_meaningful_volume():
    from kings.manager import _liquidation_context_score
    assert _liquidation_context_score("SHORT", {"long_liquidation_usd": 200000, "short_liquidation_usd": 50000})["score_adjustment"] == 2
    assert _liquidation_context_score("LONG", {"long_liquidation_usd": 20000, "short_liquidation_usd": 10000})["score_adjustment"] == 0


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
    from datetime import datetime, timezone
    from kings.manager import KingsManager

    class FakeBlockmetric:
        async def liquidation_summary(self, hours=24, coin=None):
            assert hours == 24
            assert coin == "AAVE"
            return {"data": {"longUsd": 150000, "shortUsd": 60000,
                             "updatedAt": datetime.now(timezone.utc).isoformat()},
                    "meta": {}}

    manager = KingsManager.__new__(KingsManager)
    manager.blockmetric = FakeBlockmetric()
    manager.bingx = None
    result = await manager._external_market_context("AAVEUSDT")
    assert result["sources"]["blockmetric"]["status"] == "RESPONSE_VALIDATED"
    assert result["sources"]["blockmetric"]["data"]["long_liquidation_usd"] == 150000


@pytest.mark.asyncio
async def test_bingx_open_interest_requires_matching_symbol_and_fresh_timestamp():
    import time
    from kings.manager import KingsManager
    class FakeBingX:
        async def premium_index(self, symbol):
            return {"code": 0, "data": {"symbol": "NEAR-USDT", "lastFundingRate": "0.0001"}}
        async def open_interest(self, symbol):
            return {"code": 0, "data": {"symbol": "NEAR-USDT", "openInterest": "12345", "time": int(time.time() * 1000)}}
    manager = KingsManager.__new__(KingsManager)
    manager.bingx = FakeBingX()
    manager.blockmetric = None
    result = await manager._external_market_context("NEARUSDT")
    assert result["sources"]["bingx"]["status"] == "RESPONSE_VALIDATED"
    assert result["sources"]["bingx"]["open_interest"]["open_interest"] == 12345.0


def test_funding_context_accepts_documented_bingx_time_timestamp():
    import time
    from kings.manager import _funding_context_score
    payload = {"data": {"symbol": "NEAR-USDT", "time": int(time.time() * 1000), "lastFundingRate": "0.001"}}
    assert _funding_context_score("SHORT", payload, 0.0005, expected_symbol="NEARUSDT")["score_adjustment"] == 3







@pytest.mark.parametrize("bad_value", [float("nan"), float("inf"), float("-inf")])
def test_blockmetric_summary_rejects_non_finite_liquidation_totals(bad_value):
    from datetime import datetime, timezone
    from kings.integrations.providers import normalize_blockmetric_summary
    payload = {"data": {"longUsd": bad_value, "shortUsd": 200000,
                        "updatedAt": datetime.now(timezone.utc).isoformat()}}
    with pytest.raises(ValueError, match="totals are invalid"):
        normalize_blockmetric_summary(payload, symbol="NEARUSDT")


def test_liquidation_context_rejects_non_finite_totals():
    from kings.manager import _liquidation_context_score
    result = _liquidation_context_score("LONG", {
        "long_liquidation_usd": float("nan"),
        "short_liquidation_usd": 200000,
    })
    assert result["score_adjustment"] == 0
    assert result["status"] == "INVALID_OR_INSUFFICIENT_LIQUIDATION_VOLUME"


