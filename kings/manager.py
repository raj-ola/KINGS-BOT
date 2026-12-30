
import asyncio
import json
import logging
import math
import time
from types import SimpleNamespace

from .models import SYMBOLS, utc_now
from .market_data import BlofinFuturesClient
from .strategy import analyze, analyze_swing, ema
from .storage import Store
from .notifications import notify
from .orderbook_controller import OrderBookController
from .liquidity import assess_liquidity
from .config import settings
from .integrations.providers import (
    BlockmetricClient, BingXSwapClient, normalize_blockmetric_summary,
)
from .engines import GeneralManager
from .consensus import evaluate_cross_provider_consensus
from .peir_client import PeirClient, PeirClientError, PeirClientPayloadError


log = logging.getLogger("kings")


def fmt_candidate(
    candidate,
    liquidity=None,
    event_label="SIGNAL",
    revision=None,
    generation=None,
):
    message = (
        f"KINGS {event_label} - "
        f"{candidate.symbol} {candidate.side}\n"
        f"Method: {candidate.method} | Grade: {candidate.grade}\n"
        f"Entry zone: {candidate.entry_low} - {candidate.entry_high}\n"
        f"POI anchor: {getattr(candidate, 'setup_level', 'unknown')}\n"
        f"Structural stop: {candidate.stop}\n"
        f"TP1 / TP2 / TP3: "
        f"{' / '.join(map(str, candidate.targets))}\n"
        f"Gross R to TP1: {candidate.rr_to_tp1}R\n"
        f"Reason: {candidate.rationale}\n"
        f"Status: {candidate.status}\n"
    )

    if revision is not None:
        message += f"Revision: {revision}\n"

    if generation is not None:
        message += f"Opportunity generation: {generation}\n"

    consensus = getattr(candidate, "cross_provider_consensus", None)
    if isinstance(consensus, dict):
        message += (
            "Provider consensus: "
            f"{consensus.get('status', 'UNAVAILABLE')} / "
            f"{consensus.get('strength', 'NONE')} "
            f"(adjustment {consensus.get('ranking_adjustment', 0)})\n"
        )

    if settings.peir_enabled:
        message += "Execution delegated to authenticated PEIR; provider execution and lifecycle state are PEIR-owned."
    else:
        message += "Observation-only mode; no provider order was placed."

    if liquidity is not None:
        message += (
            f"\nVisible liquidity: "
            f"{liquidity.get('status', 'UNAVAILABLE')}"
            f" | Imbalance: {liquidity.get('imbalance')}"
            f" | Spread (bps): {liquidity.get('spread_bps')}"
            f"\nLiquidity note: {liquidity.get('reason')}"
        )

    return message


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
    if age_seconds < -30 or age_seconds > max_age_seconds:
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
        self.client = BlofinFuturesClient()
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
        self.peir = None
        # Lifecycle snapshots must not advertise a signal revision that PEIR
        # has never accepted.  This is especially important when an existing
        # KINGS database is connected to a fresh PEIR ledger.
        self._peir_signal_ids = set()
        self._peir_state = {
            "status": "DISABLED",
            "endpoint_ready": False,
            "last_success_at": None,
            "last_failure_at": None,
            "last_error": None,
            "consecutive_failures": 0,
            "signals_published": 0,
            "lifecycle_published": 0,
            "edge_published": 0,
        }
        if settings.peir_enabled:
            try:
                self.peir = PeirClient.from_secret_file(
                    settings.peir_base_url,
                    settings.peir_hmac_secret_file,
                    timeout_seconds=settings.peir_timeout_seconds,
                    max_retries=settings.peir_max_retries,
                )
                self._peir_state["status"] = "CONFIGURED"
            except PeirClientError as exc:
                self._peir_state["status"] = "CONFIG_ERROR"
                self._peir_state["last_error"] = type(exc).__name__
                log.error(
                    "PEIR publisher disabled due to configuration error: %s",
                    type(exc).__name__,
                )

    def _probe_peir(self) -> bool:
        publisher = getattr(self, "peir", None)
        if publisher is None or not callable(getattr(publisher, "probe", None)):
            return False
        try:
            publisher.probe()
        except Exception as exc:
            self._record_peir_failure(exc)
            self._peir_state["endpoint_ready"] = False
            return False
        self._peir_state["endpoint_ready"] = True
        self._record_peir_success("health")
        return True

    def market_monitor_health(self):
        state = getattr(self, "market_monitor", {}) or {}
        return {
            "last_event_at": state.get("last_event_at"),
            "last_event_delay_ms": state.get("last_event_delay_ms"),
            "events_processed": state.get("events_processed", 0),
            "notification_failures": state.get("notification_failures", 0),
            "note": "Observed exchange-price events; exchange execution is not confirmed by this monitor.",
        }

    def peir_health(self):
        state = getattr(self, "_peir_state", None) or {
            "status": "DISABLED",
            "last_success_at": None,
            "last_failure_at": None,
            "last_error": None,
            "consecutive_failures": 0,
            "signals_published": 0,
            "lifecycle_published": 0,
            "edge_published": 0,
        }
        delegated = bool(getattr(self, "peir", None))
        return {
            "status": state.get("status", "DISABLED"),
            "enabled": bool(getattr(self, "peir", None)),
            "endpoint_ready": bool(state.get("endpoint_ready", False)),
            "last_success_at": state.get("last_success_at"),
            "last_failure_at": state.get("last_failure_at"),
            "last_error": state.get("last_error"),
            "consecutive_failures": state.get("consecutive_failures", 0),
            "signals_published": state.get("signals_published", 0),
            "lifecycle_published": state.get("lifecycle_published", 0),
            "edge_published": state.get("edge_published", 0),
            "note": (
                "Authenticated KINGS signals are delegated to PEIR; provider execution "
                "and lifecycle management remain PEIR responsibilities."
                if delegated else
                "PEIR publisher is disabled; KINGS does not place exchange orders."
            ),
        }

    def _record_peir_success(self, kind):
        state = getattr(self, "_peir_state", None)
        if state is None:
            return
        state["status"] = "CONNECTED"
        state["last_success_at"] = utc_now()
        state["last_error"] = None
        state["consecutive_failures"] = 0
        state[f"{kind}_published"] = int(state.get(f"{kind}_published", 0)) + 1

    def _record_peir_failure(self, exc):
        state = getattr(self, "_peir_state", None)
        if state is None:
            return
        state["status"] = "DEGRADED"
        state["last_failure_at"] = utc_now()
        state["last_error"] = type(exc).__name__
        state["consecutive_failures"] = int(state.get("consecutive_failures", 0)) + 1

    @staticmethod
    def _peir_signal_payload(candidate, outcome):
        signal_id = int(outcome["signal_id"])
        generation = int(outcome.get("generation") or 1)
        revision = int(outcome.get("revision") or 1)
        entry_low = float(candidate.entry_low)
        entry_high = float(candidate.entry_high)
        if entry_low <= 0 or entry_high <= 0 or entry_low > entry_high:
            raise PeirClientPayloadError("signal.entry_zone_invalid")
        source_payload = outcome.get("payload")
        observed_at = (
            source_payload.get("created_at")
            if isinstance(source_payload, dict)
            else None
        ) or getattr(candidate, "created_at", None)
        if not isinstance(observed_at, str) or not observed_at:
            raise PeirClientPayloadError("signal.created_at_missing")
        metadata = {
            "entry_mapping": "zone_midpoint",
            "entry_low": entry_low,
            "entry_high": entry_high,
            "method": str(candidate.method)[:128],
            "grade": str(getattr(candidate, "grade", "UNKNOWN"))[:32],
            "rationale": str(getattr(candidate, "rationale", ""))[:512],
            "structural_invalidation": float(candidate.structural_invalidation),
            "source_candle_close": getattr(candidate, "source_candle_close", None),
            "engine": getattr(candidate, "engine", None),
            "manager_score": getattr(candidate, "manager_score", None),
            "generation": generation,
            "revision": revision,
        }
        return {
            "contract_version": "peir.signal.v1",
            "source_bot": "KINGS",
            "signal_id": f"kings:{signal_id}:g{generation}:r{revision}",
            "event_id": f"kings:event:{signal_id}:g{generation}:r{revision}",
            "symbol": str(candidate.symbol).upper(),
            "side": str(candidate.side).upper(),
            "status": str(candidate.status).upper(),
            "entry_price": (entry_low + entry_high) / 2,
            "stop_price": float(candidate.stop),
            "targets": [float(value) for value in candidate.targets],
            "observed_at": observed_at,
            "strategy_version": f"kings:{str(candidate.method)[:112]}",
            "metadata": metadata,
        }

    @staticmethod
    def _peir_signal_payload_from_row(row):
        """Rebuild one PEIR signal envelope from durable KINGS state."""
        try:
            payload = json.loads(row.get("payload") or "{}")
            candidate = SimpleNamespace(
                symbol=row["symbol"],
                side=row["side"],
                method=row.get("method") or payload["method"],
                grade=payload.get("grade", "UNKNOWN"),
                entry_low=float(payload["entry_low"]),
                entry_high=float(payload["entry_high"]),
                stop=float(payload["stop"]),
                targets=[float(value) for value in payload["targets"]],
                structural_invalidation=float(payload["structural_invalidation"]),
                rationale=payload.get("rationale", ""),
                status=row.get("status") or payload.get("status", "ACTIONABLE_SIGNAL"),
                source_candle_close=payload.get("source_candle_close"),
                engine=payload.get("engine"),
                manager_score=payload.get("manager_score"),
                created_at=payload.get("created_at") or row.get("created_at"),
            )
            return KingsManager._peir_signal_payload(candidate, {
                "signal_id": int(row["id"]),
                "generation": int(row.get("generation") or 1),
                "revision": int(row.get("revision") or 1),
            })
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
            raise PeirClientPayloadError("signal.record_invalid") from exc

    def _peir_lifecycle_payload(self, started, summary):
        rows = self.store.recent_signals(limit=129)
        published_ids = getattr(self, "_peir_signal_ids", None)
        if len(rows) > 128:
            raise PeirClientPayloadError("lifecycle.signal_count_exceeded")
        prices = {
            symbol: data.get("price")
            for symbol, data in summary.get("symbols", {}).items()
            if isinstance(data, dict)
        }
        signals = []
        for row in rows:
            lifecycle_status = row.get("lifecycle_status")
            if lifecycle_status == "SUPERSEDED":
                continue
            if lifecycle_status not in {"ACTIVE", "WATCHING", "INVALIDATED", "EXPIRED", "CANCELED"}:
                raise PeirClientPayloadError("lifecycle.state_invalid")
            try:
                payload = json.loads(row.get("payload") or "{}")
                generation = int(row.get("generation") or 1)
                revision = int(row.get("revision") or 1)
                signal_row_id = int(row["id"])
                entry_low = float(payload["entry_low"])
                entry_high = float(payload["entry_high"])
                stop_price = float(payload["stop"])
                targets = [float(value) for value in payload["targets"]]
            except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
                raise PeirClientPayloadError("lifecycle.signal_record_invalid") from exc
            current_price = prices.get(row.get("symbol"))
            try:
                current_price = float(current_price) if current_price is not None else None
            except (TypeError, ValueError):
                current_price = None
            signals.append({
                "signal_id": f"kings:{signal_row_id}:g{generation}:r{revision}",
                "symbol": str(row["symbol"]).upper(),
                "side": str(row["side"]).upper(),
                "status": str(row.get("status") or payload.get("status") or "ACTIONABLE_SIGNAL").upper(),
                "lifecycle_status": lifecycle_status,
                "revision": revision,
                "generation": generation,
                "entry_low": entry_low,
                "entry_high": entry_high,
                "stop_price": stop_price,
                "targets": targets,
                "current_price": current_price,
            })
            if published_ids is not None and signals[-1]["signal_id"] not in published_ids:
                signals.pop()
        safe_started = "".join(
            char for char in str(started)
            if char.isalnum() or char in "_.:-"
        )
        return {
            "contract_version": "peir.signal_lifecycle.v1",
            "source_bot": "KINGS",
            "snapshot_id": f"kings:lifecycle:{safe_started}"[:128],
            "observed_at": str(started),
            "signals": signals,
        }

    async def _bootstrap_peir_signals(self):
        """Register current active/watch signals before lifecycle publication.

        The bootstrap is idempotent at PEIR's signal contract boundary.  It
        intentionally excludes old terminal rows from a fresh PEIR ledger;
        only signal revisions accepted during this process are eligible for
        lifecycle snapshots.
        """
        publisher = getattr(self, "peir", None)
        rows_fn = getattr(self.store, "recent_signals", None)
        if publisher is None or not callable(rows_fn):
            return
        try:
            rows = rows_fn(limit=128)
        except Exception as exc:
            self._record_peir_failure(exc)
            log.warning("PEIR signal bootstrap could not read KINGS state: %s", type(exc).__name__)
            return

        for row in rows:
            if row.get("lifecycle_status") not in {"ACTIVE", "WATCHING"}:
                continue
            try:
                payload = self._peir_signal_payload_from_row(row)
                await asyncio.to_thread(publisher.send_signal, payload)
                self._peir_signal_ids.add(payload["signal_id"])
                self._record_peir_success("signals")
            except Exception as exc:
                self._record_peir_failure(exc)
                log.warning("PEIR signal bootstrap failed: %s", type(exc).__name__)

    async def _publish_peir_signal(self, candidate, outcome, summary):
        publisher = getattr(self, "peir", None)
        if publisher is None:
            return
        if self._peir_state.get("endpoint_ready", True) is False and not self._probe_peir():
            summary["peir"]["failures"] += 1
            return
        try:
            payload = self._peir_signal_payload(candidate, outcome)
            await asyncio.to_thread(publisher.send_signal, payload)
            self._peir_signal_ids.add(payload["signal_id"])
            self._record_peir_success("signals")
            summary["peir"]["signals_published"] += 1
        except Exception as exc:
            self._record_peir_failure(exc)
            summary["peir"]["failures"] += 1
            log.warning("PEIR signal publication failed: %s", type(exc).__name__)

    async def _publish_peir_lifecycle(self, started, summary):
        publisher = getattr(self, "peir", None)
        if publisher is None:
            return
        if self._peir_state.get("endpoint_ready", True) is False and not self._probe_peir():
            summary["peir"]["failures"] += 1
            return
        try:
            payload = self._peir_lifecycle_payload(started, summary)
            await asyncio.to_thread(publisher.send_lifecycle, payload)
            self._record_peir_success("lifecycle")
            summary["peir"]["lifecycle_published"] += 1
        except Exception as exc:
            self._record_peir_failure(exc)
            summary["peir"]["failures"] += 1
            log.warning("PEIR lifecycle publication failed: %s", type(exc).__name__)

    def _peir_edge_payload(self, measured_at):
        performance = self.store.performance()
        # Keep the timestamp readable and deterministic while normalizing
        # characters outside PEIR's bounded identifier contract (notably the
        # ISO-8601 UTC-offset ``+`` separator).
        safe_started = "".join(
            char if char.isalnum() or char in "_.:-" else "_"
            for char in str(measured_at))
        closed_trades = int(performance.get("trades") or 0)
        realized_pnl = performance.get("realized_pnl") if closed_trades else None
        raw_win_rate = performance.get("win_rate")
        win_rate = None
        if raw_win_rate is not None:
            try:
                win_rate = max(0.0, min(1.0, float(raw_win_rate) / 100.0))
            except (TypeError, ValueError):
                win_rate = None
        return {
            "snapshot_id": f"kings:edge:{safe_started}"[:128],
            "edge_id": "kings-edge",
            "edge_version": "kings-edge.v1",
            "measured_at": str(measured_at),
            "sample_count": int(performance.get("opportunities") or 0),
            "closed_trades": closed_trades,
            "realized_pnl": realized_pnl,
            "unrealized_pnl": None,
            "win_rate": win_rate,
            "max_drawdown": None,
            "profit_factor": None,
            "status": "NOT_VERIFIED",
            "deployment_status": "PAPER",
            "source": "BOT_ATTESTED",
            "strategy_ref": "KINGS",
            "notes": "Bot-derived paper snapshot; independent review and provider fill verification remain open.",
        }

    async def _publish_peir_edge_snapshot(self, measured_at, summary):
        publisher = getattr(self, "peir", None)
        if publisher is None or not callable(getattr(publisher, "send_edge_performance", None)):
            return
        if self._peir_state.get("endpoint_ready", True) is False and not self._probe_peir():
            summary["peir"]["failures"] += 1
            return
        try:
            payload = self._peir_edge_payload(measured_at)
            await asyncio.to_thread(publisher.send_edge_performance, payload)
            self._record_peir_success("edge")
            summary["peir"]["edge_published"] += 1
        except Exception as exc:
            self._record_peir_failure(exc)
            summary["peir"]["failures"] += 1
            log.warning("PEIR edge snapshot publication failed: %s", type(exc).__name__)

    async def _on_market_event(self, event):
        """Observe live exchange prices; touches never imply an executed order."""
        payload = event.get("payload") if isinstance(event, dict) else None
        if not isinstance(payload, dict):
            return
        event_type = payload.get("e")
        # The normalized price stream is bounded. Avoid querying SQLite on
        # every aggTrade tick, which can be dozens per second per symbol.
        if event_type not in {"priceUpdate", "markPriceUpdate"}:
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
            if low <= price <= high:
                touches.append("ENTRY_ZONE_TOUCH")
            # A signal is not a confirmed position. Do not announce signal-level
            # SL/TP hits as trade outcomes; only user-confirmed open trades below
            # receive stop/target price observations.
            if (side == "LONG" and price <= stop) or (side == "SHORT" and price >= stop):
                touches.append("SIGNAL_STRUCTURAL_INVALIDATION_PRICE_TOUCH")
            for touch in touches:
                if self.store.record_market_touch("SIGNAL", row["id"], row.get("generation", 1), touch, price):
                    notices.append(f"{symbol} {side} signal #{row['id']}: {touch} at {price}.")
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
                if self.store.record_market_touch("TRADE", trade["id"], 1, touch, price):
                    notices.append(f"{symbol} {side} trade #{trade['id']}: {touch} at {price}.")
        if notices:
            message = "KINGS LIVE PRICE OBSERVATION\n" + "\n".join(notices)
            message += "\nObserved market-price touch only; not proof of order fill, stop execution, or TP execution."
            if not await notify(message):
                state["notification_failures"] = int(state.get("notification_failures", 0)) + 1
                log.warning("Live price-touch notification could not be delivered.")

    async def start(self):
        if self.orderbook_started:
            return True

        try:
            await self.orderbook.start()
            self.orderbook_started = True
            self.orderbook_start_error = None
            if getattr(self, "peir", None) is not None:
                self._probe_peir()
            await self._bootstrap_peir_signals()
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
            label = "SIGNAL"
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

        message = fmt_candidate(
            candidate,
            liquidity,
            event_label=label,
            revision=outcome.get("revision"),
            generation=outcome.get("generation"),
        )
        performance = getattr(self.store, "performance", None)
        stats = performance() if callable(performance) else {
            "win_rate": 0.0, "loss_rate": 0.0, "trades": 0,
            "realized_pnl": 0.0,
        }
        message += (
            "\n\n📊 PERFORMANCE — confirmed trades only\n"
            f"Win {stats['win_rate']:.1f}% · Loss {stats['loss_rate']:.1f}% · "
            f"BE {stats.get('breakeven_rate', 0.0):.1f}% · "
            f"Invalid {stats.get('invalid_rate', 0.0):.1f}% · "
            f"{stats['trades']} closed · Realized P&L {stats['realized_pnl']:.4f}"
        )
        keyboard = {"inline_keyboard": [[
            {"text": "Open trades", "callback_data": "dash:open"},
            {"text": "History", "callback_data": "dash:history"},
            {"text": "Performance", "callback_data": "dash:performance"},
        ]]}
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
            sent = await notify(message, reply_markup=keyboard)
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

        if invalidated or expired:
            parts = [
                f"KINGS OPPORTUNITY LIFECYCLE - {symbol}",
                f"Observed price: {price}",
            ]

            if invalidated:
                parts.append(
                    f"Structurally invalidated opportunities: {invalidated}"
                )

            if expired:
                parts.append(
                    f"Expired opportunities: {expired}"
                )

            parts.append(
                "These are signal-lifecycle updates, not "
                "confirmed trade fills or exchange closures."
            )

            sent = await notify("\n".join(parts))

            if not sent:
                summary["notification_failures"] += 1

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
            "peir": {
                "status": self.peir_health()["status"],
                "signals_published": 0,
                "lifecycle_published": 0,
                "edge_published": 0,
                "failures": 0,
            },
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
                        funding = _funding_context_score(
                            side, {"data": bingx_premium},
                            settings.funding_extreme_threshold,
                            expected_symbol=symbol,
                            max_age_seconds=settings.external_intelligence_max_age_seconds,
                        )
                        blockmetric_data = external.get("sources", {}).get("blockmetric", {}).get("data")
                        liquidation = _liquidation_context_score(side, blockmetric_data)
                        consensus = evaluate_cross_provider_consensus(
                            side, funding=funding, liquidation=liquidation,
                        )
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

                        if action in ("CREATED", "MATERIALLY_UPDATED", "REOPENED"):
                            await self._publish_peir_signal(
                                candidate,
                                outcome,
                                summary,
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
            await self._publish_peir_lifecycle(started, summary)
            await self._publish_peir_edge_snapshot(started, summary)

            status = "PARTIAL" if summary["errors"] else "OK"

            self.store.record_run(
                status,
                summary,
                started,
            )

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
        """Collect optional read-only context; never suppress the core BloFin scan."""
        result = {
            "symbol": symbol,
            "sources": {},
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
                    f"KINGS POSITION REVIEW - {symbol} {side}\n"
                    f"Trade ID: {trade_id}\n"
                    f"Entry: {entry} | Current price: {price}\n"
                    f"Original quantity: {original_text}\n"
                    f"Remaining quantity: {remaining_text}\n"
                    f"Best favourable price: {best}\n"
                    f"Maximum favourable excursion: {favourable:.8g}\n"
                    f"Current favourable movement: "
                    f"{current_favourable:.8g}\n"
                    f"Giveback: {giveback:.8g}\n"
                    f"MFE surrendered: {surrendered_text}\n"
                    f"Observed target crossings: {observed_text}\n"
                    f"Stop price crossed by ticker: {stop_touched}\n"
                    f"Confirmed trade events:\n{confirmed_text}\n"
                    f"Decision: {action}\n"
                    "A target or stop crossing is only a price observation. "
                    "It does not confirm an exchange fill or closure. "
                    "All trade actions require user confirmation."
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

                sent = await notify(message)

                if sent:
                    self._last_review_fingerprint[trade_id] = fingerprint

            except Exception:
                log.exception(
                    "Could not manage trade id=%s",
                    trade.get("id"),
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
