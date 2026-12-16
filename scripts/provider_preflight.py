"""Live read-only provider preflight for KINGS V1.2.

Run on the deployment host after setting provider environment variables.
Never prints API keys or response bodies. Exit 1 if any enabled provider fails.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import sys
from pathlib import Path

# Support direct execution as `python scripts/provider_preflight.py`.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kings.config import settings
from kings.integrations.providers import (
    BlockmetricClient, BingXSwapClient, normalize_blockmetric_summary,
)
from kings.manager import _funding_context_score
from kings.market_data import BinanceFuturesClient
from kings.models import SYMBOLS
from kings.notifications import notify


async def main(*, telegram_test: bool = False) -> int:
    clients = []
    results = {}
    failures = []
    try:
        # Binance public REST is the required core market-data dependency.
        binance = BinanceFuturesClient()
        clients.append(binance)
        for symbol in SYMBOLS:
            try:
                price, candles = await asyncio.gather(
                    binance.ticker(symbol), binance.candles_4h(symbol)
                )
                if not math.isfinite(float(price)) or float(price) <= 0 or len(candles) < 30:
                    raise ValueError("invalid price or insufficient completed 4H candles")
                results[f"binance:{symbol}"] = {
                    "status": "PASS", "price": float(price),
                    "completed_4h_candles": len(candles),
                    "last_completed_close_time": candles[-1].close_time,
                }
            except Exception as exc:
                results[f"binance:{symbol}"] = f"FAIL: {type(exc).__name__}"
                failures.append(f"binance:{symbol}")
        if settings.blockmetric_enabled:
            if not settings.blockmetric_api_key and not settings.blockmetric_allow_keyless:
                results["blockmetric"] = "FAIL: enabled but no key/keyless opt-in configured"
                failures.append("blockmetric")
            else:
                client = BlockmetricClient(settings.blockmetric_api_key)
                clients.append(client)
                for symbol in SYMBOLS:
                    try:
                        raw = await client.liquidation_summary(hours=24, coin=symbol.replace("USDT", ""))
                        normalized = normalize_blockmetric_summary(
                            raw, symbol=symbol,
                            max_age_seconds=settings.external_intelligence_max_age_seconds * 3,
                        )
                        results[f"blockmetric:{symbol}"] = {
                            "status": "PASS", "age_seconds": normalized["age_seconds"],
                            "latest_event_age_seconds": normalized.get("event_age_seconds"),
                            "freshness_basis": normalized.get("freshness_basis"),
                            "commercial": normalized.get("commercial"),
                            "attribution": normalized.get("attribution"),
                        }
                    except Exception as exc:
                        results[f"blockmetric:{symbol}"] = f"FAIL: {type(exc).__name__}"
                        failures.append(f"blockmetric:{symbol}")
        else:
            results["blockmetric"] = "DISABLED"

        if settings.bingx_enabled:
            client = BingXSwapClient()
            clients.append(client)
            for symbol in SYMBOLS:
                try:
                    premium, interest = await asyncio.gather(
                        client.premium_index(symbol), client.open_interest(symbol)
                    )
                    p = premium.get("data")
                    oi = interest.get("data")
                    p = p[0] if isinstance(p, list) and p else p
                    oi = oi[0] if isinstance(oi, list) and oi else oi
                    expected = symbol.replace("USDT", "-USDT")
                    if not isinstance(p, dict) or not isinstance(oi, dict) or oi.get("symbol") != expected:
                        raise ValueError("symbol or response schema mismatch")
                    funding = _funding_context_score(
                        "LONG", {"data": p}, settings.funding_extreme_threshold,
                        expected_symbol=symbol,
                        max_age_seconds=settings.external_intelligence_max_age_seconds,
                    )
                    funding_valid = funding["status"] in {
                        "FUNDING_NEUTRAL", "POSITIVE_FUNDING_CROWDING",
                        "NEGATIVE_FUNDING_CROWDING",
                    }
                    oi_value = float(oi.get("openInterest"))
                    oi_time = int(oi.get("time"))
                    oi_age = (__import__("time").time() * 1000 - oi_time) / 1000
                    oi_valid = math.isfinite(oi_value) and oi_value > 0 and -30 <= oi_age <= settings.external_intelligence_max_age_seconds
                    results[f"bingx:{symbol}"] = {
                        "status": "PASS" if funding_valid and oi_valid else "FAIL",
                        "funding_validation": funding["status"],
                        "open_interest_age_seconds": round(oi_age, 1),
                    }
                    if results[f"bingx:{symbol}"]["status"] != "PASS":
                        failures.append(f"bingx:{symbol}")
                except Exception as exc:
                    results[f"bingx:{symbol}"] = f"FAIL: {type(exc).__name__}"
                    failures.append(f"bingx:{symbol}")
        else:
            results["bingx"] = "DISABLED"

        if telegram_test:
            if not settings.telegram_bot_token or not settings.telegram_chat_id:
                results["telegram_test"] = "FAIL: bot token or chat ID is not configured"
                failures.append("telegram_test")
            else:
                try:
                    delivered = await notify("KINGS V1.2 Telegram preflight: delivery test succeeded. No trade or order action was taken.")
                    results["telegram_test"] = "PASS" if delivered else "FAIL: delivery returned false"
                    if not delivered:
                        failures.append("telegram_test")
                except Exception as exc:
                    results["telegram_test"] = f"FAIL: {type(exc).__name__}"
                    failures.append("telegram_test")
        else:
            results["telegram_test"] = "NOT_REQUESTED"
    finally:
        await asyncio.gather(*(client.close() for client in clients), return_exceptions=True)

    overall = "FAIL" if failures else "PASS"
    print(json.dumps({"overall": overall, "results": results,
                      "failures": failures}, indent=2))
    return 1 if failures else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="KINGS read-only provider preflight")
    parser.add_argument("--telegram-test", action="store_true",
                        help="send one explicit Telegram test message to the configured chat")
    args = parser.parse_args()
    raise SystemExit(asyncio.run(main(telegram_test=args.telegram_test)))
