from statistics import mean
from .models import Candle, Candidate, utc_now
from .config import settings

def ema(values: list[float], period: int) -> float:
    if len(values) < period:
        return mean(values) if values else 0.0
    alpha = 2 / (period + 1)
    value = mean(values[:period])
    for x in values[period:]:
        value = alpha * x + (1 - alpha) * value
    return value

def atr(candles: list[Candle], period: int = 14) -> float:
    if len(candles) < period + 1:
        return 0.0
    tr = []
    for i in range(1, len(candles)):
        c, p = candles[i], candles[i-1]
        tr.append(max(c.high-c.low, abs(c.high-p.close), abs(c.low-p.close)))
    return mean(tr[-period:])

def pivots(candles: list[Candle], left: int = 3, right: int = 3):
    highs, lows = [], []
    for i in range(left, len(candles)-right):
        window = candles[i-left:i+right+1]
        if candles[i].high == max(x.high for x in window):
            highs.append((i, candles[i].high))
        if candles[i].low == min(x.low for x in window):
            lows.append((i, candles[i].low))
    return highs, lows

def _rr(side: str, entry: float, stop: float, target: float) -> float:
    risk = abs(entry-stop)
    reward = (target-entry) if side == "LONG" else (entry-target)
    return reward/risk if risk > 0 else 0.0

def _make_candidate(symbol, side, method, lo, hi, stop, targets, invalidation,
                    rationale, close_time, current_price):
    entry = (lo+hi)/2
    rr = _rr(side, entry, stop, targets[0])
    if rr < settings.min_reward_risk:
        return None
    # A zone that price has already traversed beyond TP1 is stale; do not chase.
    if side == "LONG" and current_price >= targets[0]:
        return None
    if side == "SHORT" and current_price <= targets[0]:
        return None
    return Candidate(symbol, side, method, round(lo, 8), round(hi, 8),
                     round(stop, 8), [round(x, 8) for x in targets],
                     round(invalidation, 8), rationale, "RULE-QUALIFIED",
                     round(rr, 2), utc_now(), close_time)

def analyze(symbol: str, candles: list[Candle], current_price: float):
    """Single-pass 4H screening. Returns independently screened long/short candidates."""
    if len(candles) < 60:
        return [], {"status": "PARTIAL", "reason": "Fewer than 60 completed 4H candles."}
    closes = [c.close for c in candles]
    last = candles[-1]
    a = atr(candles)
    if not a:
        return [], {"status": "PARTIAL", "reason": "ATR could not be calculated."}
    e20, e50 = ema(closes[-100:], 20), ema(closes[-100:], 50)
    swing_highs, swing_lows = pivots(candles[-100:])
    recent_highs = [p for _, p in swing_highs[-8:]]
    recent_lows = [p for _, p in swing_lows[-8:]]
    resistance = min((x for x in recent_highs if x > last.close), default=None)
    support = max((x for x in recent_lows if x < last.close), default=None)
    candidates = []

    # Use only completed candle structure. The live ticker is used for location, not confirmation.
    bullish = e20 > e50 and last.close > e20
    bearish = e20 < e50 and last.close < e20

    # Demand/supply POI approximation: most recent confirmed pivot with subsequent displacement.
    if support is not None:
        zone_low, zone_high = support - 0.18*a, support + 0.12*a
        stop = support - 0.65*a
        target1 = resistance if resistance and resistance > zone_high else last.close + 2.0*a
        target2 = target1 + 0.8*a
        target3 = target2 + 0.8*a
        if current_price >= zone_low - 0.35*a and current_price <= target1:
            c = _make_candidate(symbol, "LONG", "4H_DEMAND_FIRST_TOUCH",
                zone_low, zone_high, stop, [target1, target2, target3],
                stop, f"4H pivot support {support:.8g}; EMA20/50 bullish={bullish}.",
                last.close_time, current_price)
            if c: candidates.append(c)

    if resistance is not None:
        zone_low, zone_high = resistance - 0.12*a, resistance + 0.18*a
        stop = resistance + 0.65*a
        target1 = support if support and support < zone_low else last.close - 2.0*a
        target2 = target1 - 0.8*a
        target3 = target2 - 0.8*a
        if current_price <= zone_high + 0.35*a and current_price >= target1:
            c = _make_candidate(symbol, "SHORT", "4H_SUPPLY_FIRST_TOUCH",
                zone_low, zone_high, stop, [target1, target2, target3],
                stop, f"4H pivot resistance {resistance:.8g}; EMA20/50 bearish={bearish}.",
                last.close_time, current_price)
            if c: candidates.append(c)

    # Independent breakout-retest candidates: require completed close through pivot,
    # followed by a pullback into the level. Never infer intrabar sequence.
    prior = candles[-2]
    if resistance and prior.close > resistance and last.low <= resistance + 0.15*a and last.close >= resistance:
        lo, hi = resistance - 0.08*a, resistance + 0.10*a
        stop = resistance - 0.55*a
        targets = [last.close + 1.8*a, last.close + 2.6*a, last.close + 3.4*a]
        c = _make_candidate(symbol, "LONG", "4H_BREAKOUT_RETEST", lo, hi, stop, targets,
                            stop, "Completed 4H close above resistance followed by retest/hold.",
                            last.close_time, current_price)
        if c: candidates.append(c)
    if support and prior.close < support and last.high >= support - 0.15*a and last.close <= support:
        lo, hi = support - 0.10*a, support + 0.08*a
        stop = support + 0.55*a
        targets = [last.close - 1.8*a, last.close - 2.6*a, last.close - 3.4*a]
        c = _make_candidate(symbol, "SHORT", "4H_BREAKDOWN_RETEST", lo, hi, stop, targets,
                            stop, "Completed 4H close below support followed by retest/rejection.",
                            last.close_time, current_price)
        if c: candidates.append(c)

    # Deduplicate same-side candidates by method/zone.
    unique = {}
    for c in candidates:
        unique[(c.side, c.method)] = c
    return list(unique.values()), {
        "status": "OK", "last_completed_4h_close": last.close_time,
        "ema20": round(e20, 8), "ema50": round(e50, 8), "atr14": round(a, 8),
        "support": support, "resistance": resistance,
        "bullish_4h_context": bullish, "bearish_4h_context": bearish
    }
