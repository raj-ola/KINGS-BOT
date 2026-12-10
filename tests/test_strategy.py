from kings.models import Candle
from kings.strategy import atr, ema
from kings.market_data import BinanceFuturesClient

def test_symbol_allowlist():
    BinanceFuturesClient._check_symbol("NEARUSDT")
    BinanceFuturesClient._check_symbol("AAVEUSDT")
    try:
        BinanceFuturesClient._check_symbol("BTCUSDT")
        assert False
    except ValueError:
        assert True

def test_ema():
    assert ema([1,2,3,4,5], 3) > 3

def test_atr_positive():
    cs = []
    for i in range(20):
        cs.append(Candle(i,100,102,99,101,1000,i+1))
    assert atr(cs) > 0
