
from kings.models import Candle
from kings.strategy import atr, ema
from kings.market_data import BinanceFuturesClient


def test_symbol_allowlist():
    BinanceFuturesClient._check_symbol("NEARUSDT")
    BinanceFuturesClient._check_symbol("AAVEUSDT")

    try:
        BinanceFuturesClient._check_symbol("BTCUSDT")
        assert False, "BTCUSDT must not be permitted"
    except ValueError:
        pass


def test_ema():
    assert ema([1, 2, 3, 4, 5], 3) > 3


def test_atr_positive():
    candles = []

    for i in range(20):
        candles.append(
            Candle(i, 100, 102, 99, 101, 1000, i + 1)
        )

    assert atr(candles) > 0
