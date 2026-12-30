import json
from types import SimpleNamespace

from kings.engines import GeneralManager
from kings.models import Candidate


def candidate(side, method, rr=2.0):
    return SimpleNamespace(symbol="NEARUSDT", side=side, method=method, rr_to_tp1=rr)


def test_general_manager_keeps_countertrend_when_htf_is_opposed():
    trend = candidate("SHORT", "4H_SUPPLY_FIRST_TOUCH")
    recovery = candidate("LONG", "4H_COUNTERTREND_SWEEP_RECLAIM")
    context = {"timeframes": {
        "1d": {"status": "OK", "bias": "BEARISH"},
        "3d": {"status": "OK", "bias": "BEARISH"},
        "1w": {"status": "OK", "bias": "BEARISH"},
        "1M": {"status": "OK", "bias": "BEARISH"},
    }}
    result = GeneralManager().assess([trend, recovery], context)
    assert len(result["ranked"]) == 2
    assert any(item["engine"] == "COUNTERTREND_RECOVERY" for item in result["ranked"])
    assert result["conflicts"][0]["status"] == "OPPOSING_SETUP_REQUIRES_MANUAL_REVIEW"
    assert result["execution"] == "RANKED_FOR_HANDOFF"


def test_4h_candidate_is_not_relabelled_as_swing_when_htfs_align():
    candidate_long = candidate("LONG", "4H_BREAKOUT_RETEST")
    context = {"timeframes": {
        "1d": {"status": "OK", "bias": "BULLISH"},
        "3d": {"status": "OK", "bias": "BULLISH"},
        "1w": {"status": "OK", "bias": "BULLISH"},
        "1M": {"status": "OK", "bias": "BULLISH"},
    }}
    result = GeneralManager().assess([candidate_long], context)
    assert result["ranked"][0]["engine"] == "TREND_FOLLOWING"


def test_independent_swing_candidate_is_not_vetoed_by_opposing_htfs():
    swing_long = candidate("LONG", "SWING_1D_DEMAND_PULLBACK")
    context = {"timeframes": {
        "1d": {"status": "OK", "bias": "BEARISH"},
        "3d": {"status": "OK", "bias": "BEARISH"},
        "1w": {"status": "OK", "bias": "BEARISH"},
        "1M": {"status": "OK", "bias": "BEARISH"},
    }}
    result = GeneralManager().assess([swing_long], context)
    assert result["ranked"][0]["engine"] == "SWING"
    assert result["ranked"][0]["score"] > 50


def test_blockmetric_adjustment_is_bounded_to_candidate_context():
    candidate_long = candidate("LONG", "4H_COUNTERTREND_SWEEP_RECLAIM")
    candidate_long._provider_context = {"score_adjustment": 2}

    result = GeneralManager().assess([candidate_long])

    assert result["ranked"][0]["provider_adjustment"] == 2
    assert candidate_long.manager_score > 50


def test_general_manager_result_is_json_serializable():
    real_candidate = Candidate(
        symbol="NEARUSDT",
        side="LONG",
        method="4H_DEMAND_FIRST_TOUCH",
        entry_low=5.0,
        entry_high=5.1,
        stop=4.8,
        targets=[5.5, 5.9],
        structural_invalidation=4.75,
        rationale="Regression test candidate.",
        grade="A",
        rr_to_tp1=2.0,
        created_at="2026-12-14T00:00:00+00:00",
        source_candle_close=1797206400000,
    )

    result = GeneralManager().assess([real_candidate])
    encoded = json.dumps(result)

    assert '"top_candidate"' in encoded
    assert result["top_candidate"]["symbol"] == "NEARUSDT"
    assert result["top_candidate"]["side"] == "LONG"
    assert result["execution"] == "RANKED_FOR_HANDOFF"
