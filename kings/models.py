
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from typing import Literal

SYMBOLS = ("NEARUSDT", "AAVEUSDT")
Side = Literal["LONG", "SHORT"]


@dataclass
class Candle:
    open_time: int
    open: float
    high: float
    low: float
    close: float
    volume: float
    close_time: int


@dataclass
class Candidate:
    symbol: str
    side: Side
    method: str
    entry_low: float
    entry_high: float
    stop: float
    targets: list[float]
    structural_invalidation: float
    rationale: str
    grade: str
    rr_to_tp1: float
    created_at: str
    source_candle_close: int
    status: str = "ACTIONABLE_SIGNAL"
    setup_level: float | None = None
    engine: str | None = None
    manager_score: float | None = None
    cross_provider_consensus: dict | None = None
    reference_price: float | None = None
    trend_alignment: str | None = None

    def to_dict(self):
        return asdict(self)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()
