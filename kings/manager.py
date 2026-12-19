
import asyncio
import json
import logging
import math
import time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from .models import SYMBOLS, utc_now
from .market_data import BinanceFuturesClient
from .strategy import analyze, analyze_swing, ema
from .storage import Store
from .notifications import delete_message, notify
from .telegram_formatting import (
    dashboard_keyboard,
    hourly_opportunity_review_message,
    lifecycle_message,
    signal_message,
)
from .orderbook_controller import OrderBookController
from .liquidity import assess_liquidity
from .config import settings
from .integrations.providers import (
    BlockmetricClient, BingXSwapClient, normalize_blockmetric_summary,
)
from .engines import GeneralManager
from .consensus import evaluate_cross_provider_consensus


log = logging.getLogger("kings")


def fmt_candidate(
    candidate,
    liquidity=None,
    event_label="SIGNAL",
    revision=None,
    generation=None,
    signal_id=None,
    stats=None,
):
    return signal_message(
        candidate,
        liquidity=liquidity,
        stats=stats,
        event_label=event_label,
        revision=revision,
        generation=generation,
        signal_id=signal_id,
    )[0]


async def _notify_once(
    store, dedupe_key, message, *, rich_html=None, reply_markup=None,
    parse_mode="HTML", retention_category=None, retention_group=None,
):
    claim = getattr(store, "claim_notification", None)
    if callable(claim) and not claim(dedupe_key):
        return True
    try:
        kwargs = {
            "reply_markup": reply_markup,
            "rich_html": rich_html,
            "parse_mode": parse_mode,
        }
        if retention_category is not None:
            kwargs.update(
                retention_store=store,
                retention_category=retention_category,
                retention_group=retention_group,
            )
        sent = await notify(message, **kwargs)
    except TypeError:
        # Keep compatibility with tests and integrations wrapping notify(message).
        sent = await notify(message)
    complete = getattr(store, "complete_notification", None)
    if callable(complete):
        complete(dedupe_key, bool(sent))
    return bool(sent)


def _funding_context_score(side, premium_payload, threshold, *, expected_symbol=None, max_age_seconds=300):
    """Small, bounded contrarian adjustment from an explicit fundingRate field."""
    if side not in ("LONG", "SHORT") or not isinstance(premium_payload, dict):
        return {"score_adjustment": 0, "status": "NO_VALID_FUNDING_FIELD"}
    data = premium_payload.get("data")
    if isinstance(data, list):
        data = data[0] if data and isinstance(data[0], dict) else None
    if not isinstance(data, dict) or "lastFundingRate" not in data and "fundingRate" not in data:
        return {"score_adjustment": 0, "status": "NO_VALID_FUNDING_FIELD"}
    if expected_symbol and data.get("symbol") != expected_symbol.replace("USDT", "-USDT"):
        return {"score_adjustment": 0, "status": "SYMBOL_MISMATCH"}
    try:
        update_time = int(data.get("updateTime", data.get("time")))
    except (TypeError, ValueError):
        return {"score_adjustment": 0, "status": "MISSING_SOURCE_TIMESTAMP"}
    age_seconds = (time.time() * 1000 - update_time) / 1000
    if age_seconds < -30:
        return {"score_adjustment": 0, "status": "STALE_SOURCE_DATA", "age_seconds": round(age_seconds, 1)}
    freshness_window = max_age_seconds
    next_funding = data.get("nextFundingTime")
    interval = data.get("fundingIntervalHours")
    try:
        interval_hours = float(interval)
        next_funding_ms = int(next_funding)
    except (TypeError, ValueError, OverflowError):
        interval_hours = 0
        next_funding_ms = 0
    now_ms = time.time() * 1000
    if (
        interval_hours in {1, 2, 4, 8}
        and next_funding_ms >= now_ms - max_age_seconds * 1000
    ):
        # BingX publishes the most recently calculated funding rate. Its
        # updateTime may remain unchanged during the funding interval; accept
        # that rate only through the documented next settlement boundary.
        freshness_window = max(
            freshness_window,
            interval_hours * 3600 + max_age_seconds,
        )
    if age_seconds > freshness_window:
        return {"score_adjustment": 0, "status": "STALE_SOURCE_DATA", "age_seconds": round(age_seconds, 1)}
    raw = data.get("lastFundingRate", data.get("fundingRate"))
    try:
        rate = float(raw)
    except (TypeError, ValueError):
        return {"score_adjustment": 0, "status": "INVALID_FUNDING_FIELD"}
    if not (-0.05 <= rate <= 0.05):
        return {"score_adjustment": 0, "status": "FUNDING_OUT_OF_RANGE"}
    if rate >= threshold:
        return {"score_adjustment": 3 if side == "SHORT" else -3,
                "status": "POSITIVE_FUNDING_CROWDING", "funding_rate": rate}
    if rate <= -threshold:
        return {"score_adjustment": 3 if side == "LONG" else -3,
                "status": "NEGATIVE_FUNDING_CROWDING", "funding_rate": rate}
    return {"score_adjustment": 0, "status": "FUNDING_NEUTRAL", "funding_rate": rate}




def _liquidation_context_score(side, liquidation_context, minimum_total_usd=100000.0):
    """Very small corroboration score from fresh, coin-filtered liquidation totals."""
    if side not in ("LONG", "SHORT") or not isinstance(liquidation_context, dict):
        return {"score_adjustment": 0, "status": "NO_VALID_LIQUIDATION_CONTEXT"}
    try:
        long_usd = float(liquidation_context["long_liquidation_usd"])
        short_usd = float(liquidation_context["short_liquidation_usd"])
    except (KeyError, TypeError, ValueError):
        return {"score_adjustment": 0, "status": "INVALID_LIQUIDATION_TOTALS"}
    if (not math.isfinite(long_usd) or not math.isfinite(short_usd)
            or long_usd < 0 or short_usd < 0
            or long_usd + short_usd < minimum_total_usd):
        return {"score_adjustment": 0, "status": "INVALID_OR_INSUFFICIENT_LIQUIDATION_VOLUME"}
    ratio = max(long_usd, short_usd) / max(min(long_usd, short_usd), 1.0)
    if ratio < 1.5:
        return {"score_adjustment": 0, "status": "BALANCED_LIQUIDATIONS"}
    # Long liquidations reinforce downside pressure; short liquidations reinforce upside pressure.
    pressured_side = "SHORT" if long_usd > short_usd else "LONG"
    adjustment = 2 if side == pressured_side else -2
    return {"score_adjustment": adjustment, "status": "LIQUIDATION_IMBALANCE_CORROBORATION",
            "long_liquidation_usd": long_usd, "short_liquidation_usd": short_usd,
            "dominance_ratio": round(ratio, 2)}


class KingsManager:
    def __init__(self):
        self.client = BinanceFuturesClient()
        self.store = Store()
        self.last_scan = None
        self.last_scan_status = None
        self._last_review_fingerprint = {}
        self.orderbook = OrderBookController(on_market_event=self._on_market_event)
        self.orderbook_started = False
        self.orderbook_start_error = None
        self.blockmetric = (
            BlockmetricClient(settings.blockmetric_api_key)
            if settings.blockmetric_enabled and (settings.blockmetric_api_key or settings.blockmetric_allow_keyless) else None
        )
        self.bingx = BingXSwapClient() if settings.bingx_enabled else None
        self.general_manager = GeneralManager()
        self.market_monitor = {"last_event_at": None, "last_event_delay_ms": None,
                              "events_processed": 0, "notification_failures": 0}

    def market_monitor_health(self):
        state = getattr(self, "market_monitor", {}) or {}
        return {
            "last_event_at": state.get("last_event_at"),
            "last_event_delay_ms": state.get("last_event_delay_ms"),
            "events_processed": state.get("events_processed", 0),
            "notification_failures": state.get("notification_failures", 0),
            "note": "Observed mark-price events; exchange execution is not confirmed by this monitor.",
        }

    async def _on_market_event(self, event):
        """Observe live trade/mark prices; touches never imply an executed order."""
        payload = event.get("payload") if isinstance(event, dict) else None
        if not isinstance(payload, dict):
            return
        event_type = payload.get("e")
        # Mark price stream is one update per second. Avoid querying SQLite on
        # every aggTrade tick, which can be dozens per second per symbol.
        if event_type != "markPriceUpdate":
            return
        raw_price = payload.get("p")
        try:
            price = float(raw_price)
        except (TypeError, ValueError):
            return
        if price <= 0:
            return
        state = getattr(self, "market_monitor", None)
        if state is None:
            state = {"last_event_at": None, "last_event_delay_ms": None,
                     "events_processed": 0, "notification_failures": 0}
            self.market_monitor = state
        state["last_event_at"] = utc_now()
        state["events_processed"] = int(state.get("events_processed", 0)) + 1
        event_time = payload.get("E")
        try:
            delay_ms = int(time.time() * 1000) - int(event_time)
            state["last_event_delay_ms"] = delay_ms if delay_ms >= 0 else None
        except (TypeError, ValueError):
            state["last_event_delay_ms"] = None
        symbol = event.get("symbol")
        if symbol not in SYMBOLS:
            return
        notices = []
        for row in self.store.recent_signals(limit=200):
            if row.get("symbol") != symbol or row.get("lifecycle_status") not in ("ACTIVE", "WATCHING"):
                continue
            try:
                data = json.loads(row.get("payload") or "{}")
                low, high = float(data["entry_low"]), float(data["entry_high"])
                side = row.get("side")
                stop = float(data["stop"])
                targets = [float(x) for x in data.get("targets", [])]
            except (KeyError, TypeError, ValueError, json.JSONDecodeError):
                continue
            touches = []
            if side == "LONG" and price > high:
                distance = (price - high) / max(high, 1e-12)
                if distance <= 0.003:
                    touches.append("ENTRY_APPROACHING")
            elif side == "SHORT" and price < low:
                distance = (low - price) / max(low, 1e-12)
                if distance <= 0.003:
                    touches.append("ENTRY_APPROACHING")
            if low <= price <= high:
                touches.append("ENTRY_ZONE_TOUCH")
            # A signal is not a confirmed position. Do not announce signal-level
            # SL/TP hits as trade outcomes; only user-confirmed open trades below
            # receive stop/target price observations.
            if (side == "LONG" and price <= stop) or (side == "SHORT" and price >= stop):
                touches.append("SIGNAL_STRUCTURAL_INVALIDATION_PRICE_TOUCH")
            for touch in touches:
                generation = row.get("generation", 1)
                fresh = self.store.record_market_touch(
                    "SIGNAL", row["id"], generation, touch, price
                )
                exists = getattr(self.store, "has_market_touch", None)
                if fresh or (callable(exists) and exists("SIGNAL", row["id"], generation, touch)):
                    notes = {
                        "ENTRY_APPROACHING": "Observed price is within 0.3% of the entry zone.",
                        "ENTRY_ZONE_TOUCH": "Observed entry-zone price touch; no fill is inferred.",
                        "SIGNAL_STRUCTURAL_INVALIDATION_PRICE_TOUCH": "Observed invalidation-level crossing; review alert only.",
                    }.get(touch, "Signal lifecycle observation.")
                    notices.append({
                        "owner_type": "SIGNAL", "owner_id": row["id"],
                        "generation": generation, "event_type": touch,
                        "signal_id": row["id"], "revision": row.get("revision"),
                        "symbol": symbol, "side": side,
                        "lifecycle_status": row.get("lifecycle_status", "ACTIVE"),
                        "price": price, "notes": notes,
                    })
        for trade in self.store.trades(open_only=True):
            if trade.get("symbol") != symbol:
                continue
            try:
                side = trade["side"]
                stop = float(trade["stop_price"])
                targets = json.loads(trade.get("targets") or "[]") if isinstance(trade.get("targets"), str) else trade.get("targets", [])
            except (KeyError, TypeError, ValueError, json.JSONDecodeError):
                continue
            touches = []
            if (side == "LONG" and price <= stop) or (side == "SHORT" and price >= stop):
                touches.append("OBSERVED_STOP_PRICE_TOUCH")
            for index, target in enumerate(targets, 1):
                target = float(target)
                if (side == "LONG" and price >= target) or (side == "SHORT" and price <= target):
                    touches.append(f"OBSERVED_TP{index}_PRICE_TOUCH")
            for touch in touches:
                fresh = self.store.record_market_touch("TRADE", trade["id"], 1, touch, price)
                exists = getattr(self.store, "has_market_touch", None)
                if fresh or (callable(exists) and exists("TRADE", trade["id"], 1, touch)):
                    notices.append({
                        "owner_type": "TRADE", "owner_id": trade["id"],
                        "generation": 1, "event_type": touch,
                        "trade_id": trade["id"], "symbol": symbol, "side": side,
                        "lifecycle_status": "REVIEW ONLY",
                        "price": price,
                        "notes": "Observed market-price touch only; not proof of fill, stop execution, or TP execution.",
                    })
        for notice in notices:
            plain, rich_html = lifecycle_message(notice)
            dedupe_key = (
                f"market-touch:{notice['owner_type']}:{notice['owner_id']}:"
                f"{notice['generation']}:{notice['event_type']}"
            )
            if not await _notify_once(
                self.store,
                dedupe_key,
                plain,
                rich_html=rich_html,
                reply_markup=dashboard_keyboard(compact=True),
                retention_category=(
                    {
                        "ENTRY_APPROACHING": "ENTRY_APPROACHING",
                        "ENTRY_ZONE_TOUCH": "ENTRY_ZONE_TOUCHED",
                    }.get(notice["event_type"])
                    if notice["owner_type"] == "SIGNAL" else None
                ),
            ):
                state["notification_failures"] = int(state.get("notification_failures", 0)) + 1
                log.warning("Live price-touch notification could not be delivered.")

    async def start(self):
        if self.orderbook_started:
            return True

        try:
            await self.orderbook.start()
            self.orderbook_started = True
            self.orderbook_start_error = None
            return True

        except Exception as exc:
            self.orderbook_started = False
            self.orderbook_start_error = (
                f"{type(exc).__name__}: {exc}"
            )
            log.exception(
                "Order-book startup failed; "
                "technical scanning remains available."
            )
            return False

    def orderbook_health(self):
        try:
            result = self.orderbook.health()
        except Exception as exc:
            result = {
                "running": False,
                "error": f"{type(exc).__name__}: {exc}",
            }

        if self.orderbook_start_error:
            result["startup_error"] = self.orderbook_start_error

        return result

    @staticmethod
    def _normalise_signal_outcome(outcome):
        """
        Support the structured Store response.

        Boolean compatibility is retained for older test doubles
        and integrations while the manager is being upgraded.
        """
        if isinstance(outcome, bool):
            return {
                "action": "CREATED" if outcome else "UNCHANGED",
                "signal_id": None,
                "revision": None,
                "generation": None,
                "lifecycle_status": "ACTIVE",
                "should_alert": outcome,
            }

        if not isinstance(outcome, dict):
            raise TypeError(
                "Store.add_signal() must return a structured "
                "outcome dictionary."
            )

        required = ("action", "should_alert")

        if any(field not in outcome for field in required):
            raise ValueError(
                "Signal outcome is missing required fields."
            )

        return outcome

    async def _notify_signal_outcome(
        self,
        candidate,
        liquidity,
        outcome,
    ):
        action = outcome["action"]

        if not outcome.get("should_alert"):
            return False

        if action == "CREATED":
            label = "NEW SIGNAL"
        elif action == "MATERIALLY_UPDATED":
            label = "SIGNAL UPDATE"
        elif action == "REOPENED":
            label = "SIGNAL REOPENED"
        else:
            log.warning(
                "Unexpected notification request for signal action %s",
                action,
            )
            return False

        stats = self.store.performance() if callable(getattr(self.store, "performance", None)) else {}
        message, rich_html = signal_message(
            candidate,
            liquidity=liquidity,
            stats=stats,
            event_label=label,
            revision=outcome.get("revision"),
            generation=outcome.get("generation"),
            signal_id=outcome.get("signal_id"),
        )
        keyboard = dashboard_keyboard(compact=True)
        dedupe_key = None
        claim = getattr(self.store, "claim_notification", None)
        if callable(claim) and outcome.get("signal_id") is not None:
            dedupe_key = (
                f"signal:{outcome['signal_id']}:"
                f"{outcome.get('generation', 1)}:"
                f"{outcome.get('revision', 1)}:{action}"
            )
            if not claim(dedupe_key):
                return True
        try:
            sent = await notify(
                message,
                reply_markup=keyboard,
                rich_html=rich_html,
                parse_mode="HTML",
            )
        except TypeError:
            # Retain compatibility with integrations that wrap the legacy helper.
            sent = await notify(message)
        if dedupe_key is not None:
            complete = getattr(self.store, "complete_notification", None)
            if callable(complete):
                complete(dedupe_key, bool(sent))

        if not sent:
            log.warning(
                "Signal notification was not delivered: %s %s %s",
                candidate.symbol,
                candidate.side,
                action,
            )

        return bool(sent)

    async def _update_opportunity_lifecycle(
        self,
        symbol,
        price,
        summary,
    ):
        """
        Update active signal status using current market price.

        An absent candidate alone is never treated as invalidated.
        """
        updater = getattr(
            self.store,
            "update_signal_lifecycle",
            None,
        )

        if updater is None:
            return

        changes = updater(
            symbol,
            current_price=price,
            max_age_hours=settings.max_signal_age_hours,
        )

        invalidated = int(changes.get("invalidated", 0))
        expired = int(changes.get("expired", 0))

        summary["invalidated_signals"] += invalidated
        summary["expired_signals"] += expired

        events = changes.get("events", [])
        for event in events:
            plain, rich_html = lifecycle_message(event)
            key = (
                f"signal-lifecycle:{event['signal_id']}:{event['generation']}:"
                f"{event['revision']}:{event['event_type']}"
            )
            sent = await _notify_once(
                self.store,
                key,
                plain,
                rich_html=rich_html,
                reply_markup=dashboard_keyboard(compact=True),
                retention_category=(
                    "OPPORTUNITY_EXPIRED"
                    if event.get("event_type") == "EXPIRED" else None
                ),
            )
            if not sent:
                summary["notification_failures"] += 1

    async def _notify_hourly_opportunity_review(self, summary, now=None):
        """Send one persisted, current-price review for each completed scan hour."""
        scanned = summary.get("symbols") or {}
        if not scanned and not summary.get("errors"):
            return False

        now = now or datetime.now(timezone.utc)
        hour_key = now.astimezone(timezone.utc).strftime("%Y%m%d%H")
        review_at = now.astimezone(ZoneInfo("Africa/Lagos")).strftime(
            "%Y-%m-%d %H:%M WAT"
        )
        symbols = tuple(sorted(scanned))
        active_getter = getattr(self.store, "active_signals", None)
        if not symbols:
            active = []
        elif callable(active_getter):
            active = active_getter(symbols=symbols)
        else:
            recent_getter = getattr(self.store, "recent_signals", None)
            recent = recent_getter(limit=500) if callable(recent_getter) else []
            active = [
                row for row in recent
                if row.get("lifecycle_status") in {"ACTIVE", "WATCHING"}
                and row.get("symbol") in symbols
            ]

        opportunities = []
        for row in active:
            symbol = row.get("symbol")
            side = str(row.get("side", "")).upper()
            price = scanned.get(symbol, {}).get("price")
            try:
                payload = json.loads(row.get("payload") or "{}")
                low = float(payload["entry_low"])
                high = float(payload["entry_high"])
                stop = float(payload["stop"])
                targets = payload.get("targets") or []
                tp1 = float(targets[0]) if targets else None
                price = float(price)
                values = [low, high, stop, price]
                if tp1 is not None:
                    values.append(tp1)
                if (
                    not all(math.isfinite(value) and value > 0 for value in values)
                    or low > high
                    or side not in {"LONG", "SHORT"}
                ):
                    raise ValueError("invalid signal geometry")
            except (KeyError, TypeError, ValueError, json.JSONDecodeError):
                opportunities.append({
                    **row,
                    "entry_state": "Signal geometry or current price is unavailable; do not place or chase an order.",
                })
                continue

            if low <= price <= high:
                entry_state = (
                    "ENTRY ZONE TOUCHED. Check your exchange for an actual fill; "
                    "a price touch is not confirmation."
                )
                price_state = "inside entry zone"
            elif (side == "LONG" and price > high) or (side == "SHORT" and price < low):
                distance = (price - high) / high * 100 if side == "LONG" else (low - price) / low * 100
                entry_state = (
                    "Entry has not been reached. Wait; do not chase. A limit at the planned "
                    "zone is still within this active setup, but verify it on your exchange."
                )
                price_state = f"{distance:.2f}% beyond zone; entry not reached"
            else:
                entry_state = (
                    "Price moved through the entry zone against this setup. Check whether "
                    "your limit filled; if still unfilled, cancel it and wait for reassessment."
                )
                distance = (low - price) / low * 100 if side == "LONG" else (price - high) / high * 100
                price_state = f"{distance:.2f}% through zone"

            opportunities.append({
                **row,
                "price": price,
                "entry_low": low,
                "entry_high": high,
                "stop": stop,
                "tp1": tp1,
                "entry_state": entry_state,
                "price_state": price_state,
            })

        chunks = [opportunities[index:index + 6] for index in range(0, len(opportunities), 6)] or [[]]
        reviewed_symbols = ",".join(symbols) or "no-fresh-symbols"
        all_sent = True
        for index, chunk in enumerate(chunks, 1):
            message, rich_html = hourly_opportunity_review_message(
                review_at,
                "PARTIAL" if summary.get("errors") else "OK",
                chunk,
                part=(index, len(chunks)),
            )
            dedupe_key = (
                f"hourly-opportunity-review:{hour_key}:{reviewed_symbols}:"
                f"part-{index}-of-{len(chunks)}"
            )
            try:
                sent = await _notify_once(
                    self.store,
                    dedupe_key,
                    message,
                    rich_html=rich_html,
                    reply_markup=dashboard_keyboard(compact=True),
                    retention_category="HOURLY_OPPORTUNITY_REVIEW",
                    retention_group=hour_key,
                )
            except Exception:
                log.exception("Hourly signal review could not be delivered.")
                sent = False
            if not sent:
                all_sent = False
                summary["notification_failures"] = int(summary.get("notification_failures", 0)) + 1
        summary["hourly_opportunity_review"] = "DELIVERED" if all_sent else "FAILED"
        return all_sent

    async def cleanup_expired_telegram_messages(self):
        """Delete only previously tracked transient review/lifecycle messages."""
        getter = getattr(self.store, "due_telegram_message_deletions", None)
        complete = getattr(self.store, "complete_telegram_message_deletion", None)
        if not callable(getter) or not callable(complete):
            return 0
        due = getter(limit=50)
        for message in due:
            deleted = await delete_message(message["chat_id"], message["message_id"])
            complete(message["chat_id"], message["message_id"], deleted)
        return len(due)

    async def scan(self):
        started = utc_now()

        summary = {
            "symbols": {},
            "new_signals": 0,
            "refreshed_signals": 0,
            "materially_updated_signals": 0,
            "reopened_signals": 0,
            "unchanged_signals": 0,
            "stale_signals": 0,
            "watching_signals": 0,
            "invalidated_signals": 0,
            "expired_signals": 0,
            "notification_failures": 0,
            "errors": [],
            "providers": {
                "blockmetric": ("PENDING" if getattr(self, "blockmetric", None) else ("MISSING_API_KEY" if settings.blockmetric_enabled else "DISABLED")),
                "bingx": "DISABLED" if not getattr(self, "bingx", None) else "PENDING",
            },
        }

        blockmetric = getattr(self, "blockmetric", None)

        try:
            for symbol in SYMBOLS:
                try:
                    candles, price = await asyncio.gather(
                        self.client.candles_4h(symbol),
                        self.client.ticker(symbol),
                    )
                    timeframe_context = await self._higher_timeframe_context(symbol)

                    candidates, context = analyze(
                        symbol,
                        candles,
                        price,
                    )
                    swing_context = {"status": "UNAVAILABLE", "reason": "Daily candle fetch not attempted."}
                    try:
                        daily_candles = await self.client.candles_interval(symbol, "1d", 120)
                        swing_candidates, swing_context = analyze_swing(symbol, daily_candles, price)
                        candidates.extend(swing_candidates)
                    except Exception as swing_exc:
                        swing_context = {"status": "UNAVAILABLE", "error": type(swing_exc).__name__}
                        log.warning("Independent swing scan unavailable for %s (%s).", symbol, type(swing_exc).__name__)

                    for candidate in candidates:
                        candidate.reference_price = float(price)

                    external = await self._external_market_context(symbol)
                    if external.get("sources", {}).get("blockmetric", {}).get("status") == "RESPONSE_VALIDATED":
                        summary["providers"]["blockmetric"] = "RESPONSE_VALIDATED"
                    elif blockmetric is not None:
                        summary["providers"]["blockmetric"] = "PARTIAL_OR_UNAVAILABLE"
                    if external.get("sources", {}).get("bingx", {}).get("status") == "RESPONSE_VALIDATED":
                        summary["providers"]["bingx"] = "RESPONSE_VALIDATED"
                    elif getattr(self, "bingx", None) is not None:
                        summary["providers"]["bingx"] = "PARTIAL_OR_UNAVAILABLE"
                    book = None
                    depth = None

                    try:
                        book = self.orderbook.get_book(symbol)
                        depth = self.orderbook.get_depth(
                            symbol,
                            percent=0.5,
                        )

                    except Exception:
                        log.exception(
                            "Liquidity retrieval failed for %s",
                            symbol,
                        )

                    liquidity_assessments = []

                    for candidate in candidates:
                        try:
                            liquidity = assess_liquidity(
                                candidate,
                                book,
                                depth,
                            )

                        except Exception as exc:
                            log.exception(
                                "Liquidity assessment failed for %s; "
                                "preserving technical signal.",
                                candidate.symbol,
                            )

                            liquidity = {
                                "status": "UNAVAILABLE",
                                "imbalance": None,
                                "spread_bps": None,
                                "reason": (
                                    "Liquidity assessment failed: "
                                    f"{type(exc).__name__}."
                                ),
                            }

                        liquidity_assessments.append(liquidity)

                    candidate_scores = []
                    bingx_premium = external.get("sources", {}).get("bingx", {}).get("premium_index")
                    for candidate in candidates:
                        candidate_data = candidate.to_dict()
                        side = getattr(candidate, "side", candidate_data.get("side"))
                        funding = (
                            _funding_context_score(
                                side, {"data": bingx_premium},
                                settings.funding_extreme_threshold,
                                expected_symbol=symbol,
                                max_age_seconds=settings.external_intelligence_max_age_seconds,
                            )
                            if getattr(self, "bingx", None) is not None
                            else {"score_adjustment": 0, "status": "DISABLED"}
                        )
                        blockmetric_data = external.get("sources", {}).get("blockmetric", {}).get("data")
                        blockmetric_status = external.get("sources", {}).get("blockmetric", {}).get("status", "UNAVAILABLE")
                        liquidation = (
                            _liquidation_context_score(side, blockmetric_data)
                            if blockmetric_data is not None
                            else {"score_adjustment": 0, "status": blockmetric_status}
                        )
                        consensus = evaluate_cross_provider_consensus(
                            side, funding=funding, liquidation=liquidation,
                        )
                        candidate.cross_provider_consensus = consensus
                        combined_adjustment = consensus["ranking_adjustment"]
                        # Attach this candidate's own evidence before GM
                        # arbitration. A side-keyed dictionary would overwrite
                        # evidence when multiple LONG or SHORT candidates exist.
                        candidate._provider_context = {
                            "score_adjustment": combined_adjustment,
                            "funding": funding,
                            "liquidation": liquidation,
                            "consensus": consensus,
                        }
                        candidate_scores.append({
                            "symbol": candidate_data.get("symbol", symbol),
                            "side": side,
                            "method": candidate_data.get("method"),
                            "technical_rr": getattr(candidate, "rr_to_tp1", candidate_data.get("rr_to_tp1", 0.0)),
                            "funding_context": funding,
                            "liquidation_context": liquidation,
                            "cross_provider_consensus": consensus,
                            "ranking_adjustment": combined_adjustment,
                        })
                    candidate_scores.sort(key=lambda item: (item["ranking_adjustment"], item["technical_rr"]), reverse=True)
                    arbitration = getattr(self, "general_manager", GeneralManager()).assess(
                        candidates, timeframe_context
                    )

                    summary["symbols"][symbol] = {
                        "price": price,
                        "context": context,
                        "swing_context": swing_context,
                        "timeframe_context": timeframe_context,
                        "external_intelligence": external,
                        "candidate_ranking": candidate_scores,
                        "general_manager": arbitration,
                        "candidates": [
                            candidate.to_dict()
                            for candidate in candidates
                        ],
                        "liquidity": {
                            "book": book,
                            "depth": depth,
                            "assessments": liquidity_assessments,
                        },
                    }

                    observed_signal_ids = set()

                    for candidate, liquidity in zip(
                        candidates,
                        liquidity_assessments,
                    ):
                        raw_outcome = self.store.add_signal(candidate)

                        outcome = self._normalise_signal_outcome(
                            raw_outcome
                        )

                        action = outcome["action"]
                        signal_id = outcome.get("signal_id")

                        if (
                            signal_id is not None
                            and outcome.get("lifecycle_status")
                            in ("ACTIVE", "WATCHING")
                        ):
                            observed_signal_ids.add(int(signal_id))

                        if action == "CREATED":
                            summary["new_signals"] += 1

                        elif action == "REFRESHED":
                            summary["refreshed_signals"] += 1

                        elif action == "MATERIALLY_UPDATED":
                            summary["materially_updated_signals"] += 1

                        elif action == "REOPENED":
                            summary["reopened_signals"] += 1

                        elif action == "UNCHANGED":
                            summary["unchanged_signals"] += 1

                        elif action == "STALE":
                            # An older candle cannot replace newer
                            # opportunity data. Keep the existing POI
                            # observed, but do not notify or count it
                            # as a fresh or refreshed signal.
                            summary["stale_signals"] += 1
                            continue

                        elif action == "TERMINAL":
                            # This old generation remains terminal.
                            # Storage decides whether a newer candle
                            # is eligible to reopen it.
                            continue

                        else:
                            raise ValueError(
                                f"Unsupported signal action: {action}"
                            )

                        should_notify = (
                            action in (
                                "CREATED",
                                "MATERIALLY_UPDATED",
                                "REOPENED",
                            )
                            and outcome.get("should_alert", False)
                        )

                        if should_notify:
                            sent = await self._notify_signal_outcome(
                                candidate,
                                liquidity,
                                outcome,
                            )

                            if not sent:
                                summary["notification_failures"] += 1

                    # Signals absent from this scan remain watchable.
                    # They are not automatically invalidated.
                    watcher = getattr(
                        self.store,
                        "mark_missing_signals_watching",
                        None,
                    )

                    if watcher is not None:
                        summary["watching_signals"] += watcher(
                            symbol,
                            observed_signal_ids,
                        )

                    # Independently evaluate the price against each
                    # active/watching POI's structural invalidation,
                    # TP1 runway and configured age.
                    await self._update_opportunity_lifecycle(
                        symbol,
                        price,
                        summary,
                    )

                except Exception as exc:
                    log.exception("Scan failed for %s", symbol)

                    summary["errors"].append(
                        f"{symbol}: {type(exc).__name__}: {exc}"
                    )

            await self._manage_open_trades()
            # Edge analytics is advisory and must not change scan status or
            # block the next signal cycle when Telegram or report generation
            # has a transient failure.
            try:
                await asyncio.wait_for(self._notify_edge_reviews(), timeout=5)
                summary["edge_review"] = "DELIVERED"
            except asyncio.TimeoutError:
                summary["edge_review"] = "TIMEOUT"
                log.warning("Edge review notification timed out; signal scan remains independent.")
            except Exception as exc:
                summary["edge_review"] = "FAILED"
                log.warning(
                    "Edge review failed (%s); signal scan remains independent.",
                    type(exc).__name__,
                )
            await self._notify_hourly_opportunity_review(summary)

            status = "PARTIAL" if summary["errors"] else "OK"

            self.store.record_run(
                status,
                summary,
                started,
            )

            month_start = datetime.now(timezone.utc).replace(
                day=1, hour=0, minute=0, second=0, microsecond=0
            )
            archive = getattr(self.store, "archive_terminal_opportunities_before", None)
            archived = archive(month_start) if callable(archive) else 0
            if archived:
                log.info("Archived and pruned %s prior-month terminal opportunity details.", archived)

            self.last_scan = utc_now()
            self.last_scan_status = status

            return {
                "status": status,
                "started_at": started,
                "finished_at": self.last_scan,
                **summary,
            }

        except Exception:
            self.store.record_run(
                "FAILED",
                summary,
                started,
            )
            raise

    async def _higher_timeframe_context(self, symbol):
        """Fetch completed 1H/1D/3D/1W/1M context without replacing 4H setup logic."""
        fetcher = getattr(self.client, "candles_interval", None)
        if fetcher is None:
            return {"status": "UNAVAILABLE", "reason": "Client has no timeframe endpoint."}
        intervals = ("1h", "1d", "3d", "1w", "1M")
        results = await asyncio.gather(
            *(fetcher(symbol, interval, 120) for interval in intervals),
            return_exceptions=True,
        )
        context = {}
        for interval, result in zip(intervals, results):
            if isinstance(result, Exception):
                context[interval] = {"status": "UNAVAILABLE", "error": type(result).__name__}
                continue
            if len(result) < 20:
                context[interval] = {"status": "PARTIAL", "candles": len(result)}
                continue
            closes = [candle.close for candle in result]
            average = ema(closes[-60:], 20)
            last = result[-1]
            prior_average = ema(closes[-61:-1], 20) if len(closes) > 21 else average
            bias = "BULLISH" if last.close > average and average >= prior_average else (
                "BEARISH" if last.close < average and average <= prior_average else "MIXED"
            )
            context[interval] = {
                "status": "OK", "bias": bias,
                "last_completed_close": last.close_time,
                "ema20": round(average, 10),
                "last_close": last.close,
                "candles": len(result),
            }
        return {"status": "OK" if any(v.get("status") == "OK" for v in context.values()) else "PARTIAL",
                "timeframes": context,
                "role": "CONTEXT_ONLY_4H_REMAINS_SETUP_TIMEFRAME"}

    async def _external_market_context(self, symbol, _legacy_snapshot=None):
        """Collect optional read-only context; never suppress the core Binance scan."""
        result = {
            "symbol": symbol,
            "sources": {
                "bingx": {"status": "DISABLED"}
                if getattr(self, "bingx", None) is None
                else {"status": "PENDING"},
                "blockmetric": (
                    {"status": "MISSING_API_KEY"}
                    if settings.blockmetric_enabled
                    and not (settings.blockmetric_api_key or settings.blockmetric_allow_keyless)
                    else {"status": "DISABLED"}
                    if getattr(self, "blockmetric", None) is None
                    else {"status": "PENDING"}
                ),
            },
            "scoring_effect": "CORROBORATION_ONLY_NOT_A_SIGNAL_TRIGGER",
        }
        bingx = getattr(self, "bingx", None)
        if bingx is not None:
            try:
                premium, interest = await asyncio.gather(
                    bingx.premium_index(symbol), bingx.open_interest(symbol)
                )
                premium_data = premium.get("data")
                interest_data = interest.get("data")
                if not isinstance(premium_data, (dict, list)) or not isinstance(interest_data, (dict, list)):
                    raise ValueError("BingX market context has an unexpected data envelope.")
                premium_row = premium_data[0] if isinstance(premium_data, list) and premium_data else premium_data
                interest_row = interest_data[0] if isinstance(interest_data, list) and interest_data else interest_data
                if not isinstance(premium_row, dict) or not isinstance(interest_row, dict):
                    raise ValueError("BingX returned empty or malformed market rows.")
                expected_bingx_symbol = symbol.replace("USDT", "-USDT")
                if premium_row.get("symbol") not in (None, expected_bingx_symbol) or interest_row.get("symbol") != expected_bingx_symbol:
                    raise ValueError("BingX returned a symbol mismatch.")
                try:
                    oi_value = float(interest_row.get("openInterest"))
                    oi_time = int(interest_row.get("time"))
                except (TypeError, ValueError):
                    raise ValueError("BingX open-interest value or timestamp is invalid.")
                oi_age = (time.time() * 1000 - oi_time) / 1000
                if (not math.isfinite(oi_value) or oi_value <= 0 or oi_age < -30
                        or oi_age > settings.external_intelligence_max_age_seconds):
                    raise ValueError("BingX open-interest data is stale or invalid.")
                result["sources"]["bingx"] = {
                    "status": "RESPONSE_VALIDATED",
                    "premium_index": premium_data,
                    "open_interest": {"symbol": expected_bingx_symbol, "open_interest": oi_value,
                                      "time": oi_time, "age_seconds": round(oi_age, 1)},
                    "received_at": utc_now(),
                }
            except Exception as exc:
                result["sources"]["bingx"] = {
                    "status": "UNAVAILABLE",
                    "error": type(exc).__name__,
                }
                log.warning("BingX context unavailable for %s (%s).", symbol, type(exc).__name__)
        blockmetric = getattr(self, "blockmetric", None)
        if blockmetric is not None:
            try:
                raw = await blockmetric.liquidation_summary(hours=24, coin=symbol.replace("USDT", ""))
                normalized = normalize_blockmetric_summary(
                    raw, symbol=symbol,
                    max_age_seconds=settings.external_intelligence_max_age_seconds * 3,
                )
                result["sources"]["blockmetric"] = {
                    "status": "RESPONSE_VALIDATED", "data": normalized,
                    "received_at": utc_now(),
                }
            except Exception as exc:
                result["sources"]["blockmetric"] = {
                    "status": "UNAVAILABLE_OR_UNMAPPED", "error": type(exc).__name__,
                }
                log.warning("Blockmetric context unavailable for %s (%s).", symbol, type(exc).__name__)
        return result

    @staticmethod
    def _event_summary(events):
        lines = []

        for event in events:
            event_type = event["event_type"]
            price = event.get("price")
            quantity = event.get("quantity")

            if event_type == "USER_CONFIRMED_FILL":
                lines.append("Initial fill: user-confirmed")

            elif event_type == "PARTIAL_EXIT_CONFIRMED":
                details = []

                if quantity is not None:
                    details.append(f"quantity {quantity}")

                if price is not None:
                    details.append(f"price {price}")

                lines.append(
                    "Partial exit confirmed: "
                    + (
                        ", ".join(details)
                        if details
                        else "details unavailable"
                    )
                )

            elif event_type in (
                "STOP_CONFIRMED",
                "FULL_TP_CONFIRMED",
                "CLOSED",
            ):
                details = []

                if price is not None:
                    details.append(f"price {price}")

                if quantity is not None:
                    details.append(f"quantity {quantity}")

                lines.append(
                    f"{event_type}: "
                    + (
                        ", ".join(details)
                        if details
                        else "user-confirmed"
                    )
                )

        return lines

    async def _manage_open_trades(self):
        for trade in self.store.trades(open_only=True):
            try:
                trade_id = trade["id"]
                symbol = trade["symbol"]
                side = trade["side"]

                price = await self.client.ticker(symbol)

                entry = float(trade["entry_price"])
                stop = float(trade["stop_price"])
                original_quantity = trade.get("quantity")
                remaining_quantity = trade.get("remaining_quantity")

                if remaining_quantity is not None:
                    remaining_quantity = float(remaining_quantity)

                old_best = trade.get("best_favourable")
                old_best = (
                    float(old_best)
                    if old_best is not None
                    else entry
                )

                if side == "LONG":
                    best = max(old_best, price)
                    favourable = best - entry
                    current_favourable = price - entry
                    stop_touched = price <= stop

                elif side == "SHORT":
                    best = min(old_best, price)
                    favourable = entry - best
                    current_favourable = entry - price
                    stop_touched = price >= stop

                else:
                    log.error(
                        "Trade %s has unsupported side %s",
                        trade_id,
                        side,
                    )
                    continue

                self.store.update_best(trade_id, best)

                giveback = max(
                    0.0,
                    favourable - current_favourable,
                )

                surrendered = (
                    giveback / favourable * 100
                    if favourable > 0
                    else None
                )

                targets = json.loads(trade["targets"])
                touched = []

                for index, target in enumerate(targets[:3], 1):
                    crossed = (
                        price >= target
                        if side == "LONG"
                        else price <= target
                    )

                    if crossed:
                        touched.append(f"TP{index}")

                events = self.store.trade_events(trade_id)
                confirmed_events = self._event_summary(events)

                if stop_touched:
                    action = "EXIT REVIEW - STOP PRICE CROSSED"

                elif surrendered is not None and surrendered >= 75:
                    action = "URGENT PROFIT-PROTECTION REVIEW"

                elif surrendered is not None and surrendered >= 50:
                    action = "PROTECT PROFITS REVIEW"

                elif surrendered is not None and surrendered >= 25:
                    action = "MONITOR GIVEBACK"

                else:
                    action = "HOLD / REVIEW STRUCTURE"

                if remaining_quantity is None:
                    remaining_text = "unknown"
                else:
                    remaining_text = f"{remaining_quantity:.8g}"

                if original_quantity is None:
                    original_text = "unknown"
                else:
                    original_text = f"{float(original_quantity):.8g}"

                if surrendered is None:
                    surrendered_text = "unknown"
                    giveback_band = "unknown"

                else:
                    surrendered_text = f"{surrendered:.1f}%"
                    giveback_band = int(surrendered // 10) * 10

                observed_text = (
                    ", ".join(touched)
                    if touched
                    else "none"
                )

                confirmed_text = (
                    "\n".join(confirmed_events)
                    if confirmed_events
                    else "No confirmed exit events recorded."
                )

                message = (
                    f"KINGS · POSITION REVIEW\n\n"
                    f"{'🟢' if side == 'LONG' else '🔴'} {symbol} | {side} · Trade ID {trade_id}\n"
                    "━━━━━━━━━━━━━━━━\n"
                    "POSITION\n"
                    f"Entry: {entry} · Current price: {price}\n"
                    f"Original quantity: {original_text} · Remaining quantity: {remaining_text}\n"
                    f"Stop: {stop} · Best favourable price: {best}\n"
                    "━━━━━━━━━━━━━━━━\n"
                    "OBSERVED PRICE ACTION\n"
                    f"MFE: {favourable:.8g} · Current favourable: {current_favourable:.8g}\n"
                    f"Giveback: {giveback:.8g} · MFE surrendered: {surrendered_text}\n"
                    f"Observed target crossings: {observed_text} · Stop price crossed: {stop_touched}\n"
                    "━━━━━━━━━━━━━━━━\n"
                    "CONFIRMED TRADE HISTORY\n"
                    f"{confirmed_text}\n"
                    "━━━━━━━━━━━━━━━━\n"
                    f"Decision: {action}\n"
                    "Observed price levels do not confirm exchange fills or closures. "
                    "Manual execution only; trade actions require user confirmation."
                )

                fingerprint = (
                    action,
                    tuple(touched),
                    stop_touched,
                    remaining_quantity,
                    tuple(confirmed_events),
                    giveback_band,
                )

                if (
                    self._last_review_fingerprint.get(trade_id)
                    == fingerprint
                ):
                    continue

                fingerprint_key = json.dumps(fingerprint, separators=(",", ":"), default=str)
                dedupe_key = f"position-review:{trade_id}:{fingerprint_key}"
                sent = await _notify_once(
                    self.store,
                    dedupe_key,
                    message,
                    parse_mode=None,
                )

                if sent:
                    self._last_review_fingerprint[trade_id] = fingerprint

            except Exception:
                log.exception(
                    "Could not manage trade id=%s",
                    trade.get("id"),
                )

    async def _notify_edge_reviews(self):
        reporter = getattr(self.store, "edge_report", None)
        if not callable(reporter):
            return
        report = reporter()
        month = datetime.now(timezone.utc).strftime("%Y-%m")
        for review in report.get("decay_reviews", []):
            method = review["method"]
            engine = review["engine"]
            message = (
                "KINGS · EDGE REVIEW\n\n"
                f"{method} · {engine} · {review['symbol']} {review['side']}\n"
                f"Recent {review['recent_sample']} confirmed trades: "
                f"{review['recent_gross_expectancy_r']:.3f}R gross expectancy\n"
                f"Prior {review['prior_sample']} confirmed trades: "
                f"{review['prior_gross_expectancy_r']:.3f}R gross expectancy\n\n"
                "Review this edge manually. KINGS has not changed any strategy rules. "
                "Fees are not included."
            )
            await _notify_once(
                self.store,
                f"edge-review:{method}:{engine}:{month}",
                message,
                reply_markup=dashboard_keyboard(compact=True),
            )

    async def close(self):
        try:
            await self.orderbook.stop()

        except Exception:
            log.exception(
                "Order-book controller shutdown failed."
            )

        finally:
            self.orderbook_started = False

            try:
                await self.client.close()
            finally:
                for provider in (getattr(self, "blockmetric", None), getattr(self, "bingx", None)):
                    if provider is not None:
                        try:
                            await provider.close()
                        except Exception:
                            log.exception("Optional provider shutdown failed.")
                self.store.close()
