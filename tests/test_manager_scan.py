import asyncio
from types import SimpleNamespace

import kings.manager as manager_module
from kings.manager import KingsManager


class FakeCandidate:
    symbol = "NEARUSDT"
    side = "LONG"
    method = "BREAKOUT_RETEST"
    grade = "A"
    entry_low = 99.0
    entry_high = 100.0
    stop = 98.0
    targets = [102.0, 104.0, 106.0]
    rr_to_tp1 = 1.5
    rationale = "Verified technical setup."
    status = "ACTIONABLE_SIGNAL"

    def to_dict(self):
        return {
            "symbol": self.symbol,
            "side": self.side,
            "method": self.method,
            "grade": self.grade,
            "entry_low": self.entry_low,
            "entry_high": self.entry_high,
            "stop": self.stop,
            "targets": self.targets,
            "rr_to_tp1": self.rr_to_tp1,
            "rationale": self.rationale,
            "status": self.status,
        }


class FakeClient:
    async def candles_4h(self, symbol):
        return []

    async def ticker(self, symbol):
        return 100.0


class FakeOrderBook:
    def get_book(self, symbol):
        return {"state": "SYNCED"}

    def get_depth(self, symbol, percent=0.5):
        return {"bid_quantity": 100.0, "ask_quantity": 50.0}


class FakeStore:
    def __init__(self):
        self.signals = []
        self.run_record = None

    def add_signal(self, candidate):
        self.signals.append(candidate)
        return True

    def record_run(self, status, summary, started):
        self.run_record = (status, summary, started)

    def edge_report(self):
        raise RuntimeError("simulated edge analytics failure")


def test_liquidity_assessment_failure_does_not_suppress_technical_signal(
    monkeypatch,
):
    candidate = FakeCandidate()
    messages = []

    async def fake_notify(message):
        messages.append(message)
        return True

    def broken_assessment(candidate, book, depth):
        raise RuntimeError("Simulated liquidity assessment failure")

    async def no_open_trades():
        return None

    monkeypatch.setattr(manager_module, "SYMBOLS", ("NEARUSDT",))
    monkeypatch.setattr(
        manager_module,
        "analyze",
        lambda symbol, candles, price: ([candidate], {"trend": "tested"}),
    )
    monkeypatch.setattr(manager_module, "assess_liquidity", broken_assessment)
    monkeypatch.setattr(manager_module, "notify", fake_notify)

    manager = KingsManager.__new__(KingsManager)
    manager.client = FakeClient()
    manager.store = FakeStore()
    manager.orderbook = FakeOrderBook()
    manager.last_scan = None
    manager._last_review_fingerprint = {}
    manager._manage_open_trades = no_open_trades

    result = asyncio.run(manager.scan())

    assert result["status"] == "OK"
    assert result["edge_review"] == "FAILED"
    assert result["new_signals"] == 1
    assert manager.store.signals == [candidate]
    assert len(messages) == 2
    assert "KINGS · NEW SIGNAL" in messages[0]
    assert "🟢 <b>LONG | NEARUSDT</b>" in messages[0]
    assert "Liquidity: UNAVAILABLE" in messages[0]
    assert "Simulated liquidity assessment failure" not in messages[0]
    assert "HOURLY OPPORTUNITY REVIEW" in messages[1]
    assert manager.store.run_record[0] == "OK"
    assessment = result["symbols"]["NEARUSDT"]["liquidity"]["assessments"][0]
    assert assessment["status"] == "UNAVAILABLE"
