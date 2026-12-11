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
    monkeypatch.setattr(strategy, "ema", lambda values, period: 100.0)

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
    assert retests[0].stop > retests[0].entry_high
    assert retests[0].targets[0] < retests[0].entry_low
