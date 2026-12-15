import math


DEPTH_PERCENT = 0.5
FRESHNESS_LIMIT_SECONDS = 5.0
IMBALANCE_THRESHOLD = 0.15


def _finite_number(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None

    return number if math.isfinite(number) else None


def assess_liquidity(candidate, book, depth):
    """Assess visible order-book liquidity without changing trade signals."""

    symbol = candidate.symbol
    side = candidate.side.upper()

    result = {
        "symbol": symbol,
        "side": side,
        "status": "UNAVAILABLE",
        "reason": None,
        "depth_percent": DEPTH_PERCENT,
        "bid_quantity": None,
        "ask_quantity": None,
        "imbalance": None,
        "spread": None,
        "spread_bps": None,
        "entry_near_book": False,
        "last_update_age_seconds": None,
    }

    if side not in ("LONG", "SHORT"):
        result["reason"] = "Unsupported candidate direction."
        return result

    if not isinstance(book, dict) or not isinstance(depth, dict):
        result["reason"] = "Fresh order-book data is unavailable."
        return result

    if book.get("state") != "SYNCED":
        result["reason"] = "Order book is not synchronised."
        return result

    age = _finite_number(book.get("last_update_age_seconds"))
    if age is None or age < 0 or age > FRESHNESS_LIMIT_SECONDS:
        result["reason"] = "Order-book data is stale or has invalid age."
        return result

    bid = _finite_number(book.get("best_bid"))
    ask = _finite_number(book.get("best_ask"))
    bid_quantity = _finite_number(depth.get("bid_quantity"))
    ask_quantity = _finite_number(depth.get("ask_quantity"))
    spread = _finite_number(book.get("spread"))
    spread_bps = _finite_number(book.get("spread_bps"))

    if (
        spread is None or spread < 0
        or spread_bps is None or spread_bps < 0
    ):
        result["reason"] = "Order-book spread values are incomplete or invalid."
        return result

    if (
        bid is None or ask is None or bid <= 0 or ask <= bid
        or bid_quantity is None or ask_quantity is None
        or bid_quantity < 0 or ask_quantity < 0
    ):
        result["reason"] = "Order-book values are incomplete or invalid."
        return result

    total_quantity = bid_quantity + ask_quantity
    if total_quantity <= 0:
        result["reason"] = "No measurable visible liquidity in the depth range."
        return result

    midpoint = (bid + ask) / 2
    lower_bound = midpoint * (1 - DEPTH_PERCENT / 100)
    upper_bound = midpoint * (1 + DEPTH_PERCENT / 100)

    entry_low = _finite_number(candidate.entry_low)
    entry_high = _finite_number(candidate.entry_high)

    if (
        entry_low is None or entry_high is None
        or entry_low <= 0 or entry_high < entry_low
    ):
        result["reason"] = "Candidate entry zone is invalid."
        return result

    entry_near_book = (
        entry_low <= upper_bound and entry_high >= lower_bound
    )

    imbalance = (bid_quantity - ask_quantity) / total_quantity

    result.update({
        "bid_quantity": bid_quantity,
        "ask_quantity": ask_quantity,
        "imbalance": round(imbalance, 4),
        "spread": spread,
        "spread_bps": spread_bps,
        "entry_near_book": entry_near_book,
        "last_update_age_seconds": round(age, 3),
    })

    if not entry_near_book:
        result["status"] = "NEUTRAL"
        result["reason"] = (
            "Candidate entry zone is outside the measured 0.5% "
            "liquidity range."
        )
        return result

    directional_imbalance = imbalance if side == "LONG" else -imbalance

    if directional_imbalance >= IMBALANCE_THRESHOLD:
        result["status"] = "SUPPORTIVE"
        result["reason"] = "Visible liquidity is directionally supportive."
    elif directional_imbalance <= -IMBALANCE_THRESHOLD:
        result["status"] = "CONFLICTING"
        result["reason"] = "Visible liquidity is directionally conflicting."
    else:
        result["status"] = "NEUTRAL"
        result["reason"] = "Visible bid and ask liquidity is relatively balanced."

    return result
