from kings.models import Candle
from kings.strategy import atr, ema, analyze
from kings.market_data import BinanceFuturesClient


def test_symbol_allowlist():
    BinanceFuturesClient._check_symbol("NEARUSDT")
    BinanceFuturesClient._check_symbol("AAVEUSDT")

    try:
        BinanceFuturesClient._check_symbol("BTCUSDT")
        assert False
    except ValueError:
        assert True


def test_strategy_symbol_allowlist():
    try:
        analyze("BTCUSDT", [], 100.0)
        assert False
    except ValueError:
        assert True


def test_ema():
    assert ema([1, 2, 3, 4, 5], 3) > 3


def test_atr_positive():
    candles = [
        Candle(i, 100, 102, 99, 101, 1000, i + 1)
        for i in range(20)
    ]

    assert atr(candles) > 0


def make_candles(prior, last):
    candles = [
        Candle(i, 100, 101, 99, 100, 1000, i + 1)
        for i in range(60)
    ]
    candles[-2] = prior
    candles[-1] = last
    return candles


def test_breakout_retest_uses_previously_broken_pivot(monkeypatch):
    import kings.strategy as strategy

    monkeypatch.setattr(strategy, "atr", lambda candles: 1.0)
    monkeypatch.setattr(
        strategy,
        "pivots",
        lambda candles: ([(40, 108.0)], [(35, 95.0)])
    )
    monkeypatch.setattr(strategy, "ema", lambda values, period: 101.0 if period == 20 else 100.0)

    candles = make_candles(
        Candle(58, 109, 112, 109, 111, 1000, 59),
        Candle(59, 111, 112, 107.9, 110, 1000, 60)
    )

    candidates, context = strategy.analyze(
        "NEARUSDT", candles, 110.5
    )

    retests = [
        c for c in candidates
        if c.method == "4H_BREAKOUT_RETEST"
    ]

    assert context["status"] == "OK"
    assert len(retests) == 1
    assert retests[0].side == "LONG"
    assert retests[0].trend_alignment == "WITH_TREND"
    assert retests[0].stop < retests[0].entry_low
    assert retests[0].targets[0] > retests[0].entry_high


def test_breakdown_retest_uses_previously_broken_pivot(monkeypatch):
    import kings.strategy as strategy

    monkeypatch.setattr(strategy, "atr", lambda candles: 1.0)
    monkeypatch.setattr(
        strategy,
        "pivots",
        lambda candles: ([(35, 115.0)], [(40, 102.0)])
    )
    monkeypatch.setattr(strategy, "ema", lambda values, period: 100.0)

    candles = make_candles(
        Candle(58, 101, 101, 98, 99, 1000, 59),
        Candle(59, 99, 102.1, 98, 100, 1000, 60)
    )

    candidates, context = strategy.analyze(
        "AAVEUSDT", candles, 99.5
    )

    retests = [
        c for c in candidates
        if c.method == "4H_BREAKDOWN_RETEST"
    ]

    assert context["status"] == "OK"
    assert len(retests) == 1
    assert retests[0].side == "SHORT"
    assert retests[0].trend_alignment == "NEUTRAL_TREND"
    assert retests[0].stop > retests[0].entry_high
    assert retests[0].targets[0] < retests[0].entry_low


def test_countertrend_recovery_sweep_reclaim_is_not_vetoed_by_ema_regime(monkeypatch):
    import kings.strategy as strategy
    monkeypatch.setattr(strategy, "atr", lambda candles: 1.0)
    monkeypatch.setattr(strategy, "pivots", lambda candles: ([], []))
    monkeypatch.setattr(strategy, "ema", lambda values, period: 101.0 if period == 20 else 102.0)
    candles = [
        Candle(i, 100, 101, 99, 100, 1000, i + 1)
        for i in range(60)
    ]
    candles[-2] = Candle(58, 100, 100.5, 99.2, 99.5, 1000, 59)
    candles[-1] = Candle(59, 99.5, 100.8, 98.0, 100.2, 1200, 60)
    candidates, context = strategy.analyze("NEARUSDT", candles, 100.3)
    recovery = [c for c in candidates if c.method == "4H_COUNTERTREND_SWEEP_RECLAIM"]
    assert context["bearish_4h_context"] is True
    assert recovery and recovery[0].side == "LONG"
    assert recovery[0].trend_alignment == "COUNTERTREND"
