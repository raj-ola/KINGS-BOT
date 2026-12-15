import math

from .models import SYMBOLS


def validate_trade(symbol, side, entry_price, quantity, stop_price, targets):
    if symbol not in SYMBOLS:
        raise ValueError(f"Unsupported symbol: {symbol}")

    if side not in ("LONG", "SHORT"):
        raise ValueError("Side must be LONG or SHORT.")

    values = [entry_price, stop_price, *targets]
    if quantity is not None:
        values.append(quantity)

    if not all(
        isinstance(value, (int, float)) and math.isfinite(value)
        for value in values
    ):
        raise ValueError("All trade values must be finite numbers.")

    if entry_price <= 0 or stop_price <= 0:
        raise ValueError("Entry and stop prices must be positive.")

    if quantity is not None and quantity <= 0:
        raise ValueError("Quantity must be positive.")

    if not targets:
        raise ValueError("At least one target is required.")

    if any(target <= 0 for target in targets):
        raise ValueError("All targets must be positive.")

    if side == "LONG":
        if stop_price >= entry_price:
            raise ValueError("LONG stop must be below entry.")

        if any(target <= entry_price for target in targets):
            raise ValueError("Every LONG target must be above entry.")

        if any(a >= b for a, b in zip(targets, targets[1:])):
            raise ValueError("LONG targets must be strictly ascending.")

    else:
        if stop_price <= entry_price:
            raise ValueError("SHORT stop must be above entry.")

        if any(target >= entry_price for target in targets):
            raise ValueError("Every SHORT target must be below entry.")

        if any(a <= b for a, b in zip(targets, targets[1:])):
            raise ValueError("SHORT targets must be strictly descending.")
