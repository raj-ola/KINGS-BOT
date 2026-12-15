from kings.models import Candle
from kings.strategy import analyze_swing
from kings.engines import GeneralManager


def daily_series():
    rows = []
    # Repeated multi-day oscillation creates confirmed daily demand and supply.
    prices = [110, 116, 122, 128, 122, 116, 110, 104, 100, 104, 110, 116,
              122, 128, 122, 116, 110, 104, 100, 104, 110, 116, 122, 128,
              122, 116, 110, 104, 100, 104, 110, 116, 122, 128, 122, 116,
              110, 104, 100, 104, 110, 116, 122, 128, 122, 116, 110, 104,
              100, 104, 110, 116, 122, 128, 122, 116, 110, 104, 100, 104,
              110, 116, 122, 128, 122, 116, 110, 104, 100, 104, 110, 116,
              122, 128, 122, 116, 110, 104, 100, 104, 110, 116, 122, 128,
              122, 116, 110, 104, 100, 104, 110, 116, 122, 128, 122, 116,
              110, 104, 100, 104, 110, 116, 122, 128, 122, 116, 110, 104,
              100, 104, 110, 116, 122, 128, 122, 116, 110, 104]
    for i, close in enumerate(prices):
        rows.append(Candle(i * 86400000, close, close + 2, close - 2, close, 1000, (i + 1) * 86400000 - 1))
    return rows


def test_swing_engine_generates_independent_daily_demand_candidate():
    candidates, context = analyze_swing("NEARUSDT", daily_series(), 100.0)
    assert context["status"] == "OK"
    assert context["role"] == "INDEPENDENT_MULTI_DAY_SETUP_GENERATION"
    assert any(c.method == "SWING_1D_DEMAND_PULLBACK" for c in candidates)


def test_swing_engine_rejects_out_of_scope_symbol():
    import pytest
    with pytest.raises(ValueError, match="not permitted"):
        analyze_swing("BTCUSDT", daily_series(), 100.0)


def test_general_manager_accepts_independent_swing_candidate():
    from types import SimpleNamespace
    c = SimpleNamespace(symbol="AAVEUSDT", side="LONG", method="SWING_1D_DEMAND_PULLBACK", rr_to_tp1=2.5)
    result = GeneralManager().assess([c], {"timeframes": {}})
    assert result["ranked"][0]["engine"] == "SWING"
    assert result["ranked"][0]["score"] > 50
