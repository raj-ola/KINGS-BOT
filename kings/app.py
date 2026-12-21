import asyncio
import logging
import math
import secrets
from datetime import datetime, timezone
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, Header, HTTPException, Response
from pydantic import BaseModel, Field

from .config import settings
from .manager import KingsManager
from .models import SYMBOLS
from .trade_rules import validate_trade
from .telegram_ui import handle_update
from .telegram_polling import TelegramUpdatePoller
from .notifications import notify
from .telegram_formatting import dashboard_keyboard, trade_event_message


logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO)
)
# HTTPX logs full request URLs at INFO level. Telegram API URLs contain the
# bot token, so keep transport logs at WARNING to prevent credential exposure.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

manager = KingsManager()
scheduler_task = None
telegram_task = None
telegram_retention_task = None


async def scheduler():
    while True:
        try:
            await manager.scan()
        except Exception:
            logging.exception("KINGS scheduled scan failed")

        await asyncio.sleep(settings.scan_interval_seconds)


async def telegram_retention_scheduler():
    while True:
        try:
            await manager.cleanup_expired_telegram_messages()
        except Exception:
            logging.exception("KINGS Telegram message retention sweep failed")
        await asyncio.sleep(15)


@asynccontextmanager
async def lifespan(app: FastAPI):
    global scheduler_task
    global telegram_task
    global telegram_retention_task

    await manager.start()
    scheduler_task = asyncio.create_task(scheduler())
    if settings.telegram_bot_token and settings.telegram_updates_mode == "polling":
        telegram_task = asyncio.create_task(
            TelegramUpdatePoller(manager.store).run()
        )
    if settings.telegram_bot_token and settings.telegram_chat_id:
        telegram_retention_task = asyncio.create_task(
            telegram_retention_scheduler()
        )

    try:
        yield
    finally:
        if scheduler_task is not None:
            scheduler_task.cancel()

            try:
                await scheduler_task
            except asyncio.CancelledError:
                pass
            finally:
                scheduler_task = None

        if telegram_task is not None:
            telegram_task.cancel()
            try:
                await telegram_task
            except asyncio.CancelledError:
                pass
            finally:
                telegram_task = None

        if telegram_retention_task is not None:
            telegram_retention_task.cancel()
            try:
                await telegram_retention_task
            except asyncio.CancelledError:
                pass
            finally:
                telegram_retention_task = None

        await manager.close()


app = FastAPI(
    title="KINGS V1",
    version="1.2.1",
    lifespan=lifespan,
)


def auth(token: str | None):
    if not settings.kings_api_token:
        raise HTTPException(
            503,
            "KINGS_API_TOKEN is not configured; admin API is disabled.",
        )

    if not token or not secrets.compare_digest(
        token, settings.kings_api_token
    ):
        raise HTTPException(401, "Invalid KINGS API token.")


class TradeIn(BaseModel):
    symbol: str
    side: str
    entry_price: float = Field(gt=0, allow_inf_nan=False)
    quantity: float | None = Field(
        default=None,
        gt=0,
        allow_inf_nan=False,
    )
    stop_price: float = Field(gt=0, allow_inf_nan=False)
    targets: list[float] = Field(min_length=1)
    source_signal_id: int | None = None
    notes: str = ""


class EventIn(BaseModel):
    event_type: Literal[
        "PARTIAL_EXIT_CONFIRMED",
        "TP1_PARTIAL_CONFIRMED",
        "TP2_PARTIAL_CONFIRMED",
        "TP3_PARTIAL_CONFIRMED",
        "TP1_CONFIRMED",
        "TP2_CONFIRMED",
        "TP3_CONFIRMED",
        "STOP_CONFIRMED",
        "STRUCTURAL_SL_CONFIRMED",
        "BREAKEVEN_STOP_CONFIRMED",
        "FULL_TP_CONFIRMED",
        "CLOSED",
        "STOP_REVISED",
        "BREAKEVEN_PROTECTION_SET",
    ]
    price: float | None = Field(
        default=None,
        gt=0,
        allow_inf_nan=False,
    )
    quantity: float | None = Field(
        default=None,
        gt=0,
        allow_inf_nan=False,
    )
    notes: str = ""


@app.get("/live")
async def live():
    return {"status": "alive", "service": "kings-v1"}


@app.post("/telegram/webhook")
async def telegram_webhook(
    update: dict,
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
):
    secret = settings.telegram_webhook_secret
    if not secret:
        raise HTTPException(503, "Telegram webhook secret is not configured.")
    if not x_telegram_bot_api_secret_token or not secrets.compare_digest(
        x_telegram_bot_api_secret_token, secret
    ):
        raise HTTPException(401, "Invalid Telegram webhook secret.")
    return await handle_update(update, manager.store)


def _readiness_snapshot():
    last_scan = manager.last_scan
    if not last_scan:
        return {"status": "starting", "ready": False, "reason": "No completed scan yet."}
    if getattr(manager, "last_scan_status", None) != "OK":
        return {"status": "degraded", "ready": False,
                "reason": "The latest scan did not complete successfully for every allowed symbol.",
                "last_scan_status": getattr(manager, "last_scan_status", None)}
    try:
        stamp = datetime.fromisoformat(last_scan.replace("Z", "+00:00"))
        age = (datetime.now(timezone.utc) - stamp.astimezone(timezone.utc)).total_seconds()
    except (TypeError, ValueError):
        age = float("inf")
    max_age = max(settings.scan_interval_seconds * 2.5, 7200)
    age_value = round(age, 1) if math.isfinite(age) else None
    if age < -30 or age > max_age:
        return {"status": "degraded", "ready": False, "last_scan_age_seconds": age_value}
    return {"status": "ready", "ready": True, "last_scan": last_scan,
            "last_scan_age_seconds": round(max(age, 0.0), 1)}


@app.get("/ready")
async def ready(response: Response):
    snapshot = _readiness_snapshot()
    if not snapshot["ready"]:
        response.status_code = 503
    return snapshot


@app.get("/health")
async def health(response: Response):
    readiness = _readiness_snapshot()
    if not readiness["ready"]:
        response.status_code = 503
    return {
        "status": "ok" if readiness.get("ready") else readiness["status"],
        "service": "kings-v1",
        "last_scan": manager.last_scan,
        "readiness": readiness,
        "orderbook": manager.orderbook_health(),
        "market_monitor": manager.market_monitor_health(),
    }


@app.get("/")
async def root():
    return {
        "service": "KINGS V1",
        "symbols": SYMBOLS,
        "timeframe": "4h completed candles",
        "schedule_seconds": settings.scan_interval_seconds,
        "execution": "manual_only",
    }


@app.post("/admin/scan")
async def manual_scan(
    x_kings_token: str | None = Header(default=None),
):
    auth(x_kings_token)
    return await manager.scan()


@app.get("/admin/signals")
async def signals(
    x_kings_token: str | None = Header(default=None),
):
    auth(x_kings_token)
    return manager.store.recent_signals()


@app.get("/admin/signals/{signal_id}/history")
async def signal_history(
    signal_id: int,
    x_kings_token: str | None = Header(default=None),
):
    auth(x_kings_token)

    if signal_id <= 0:
        raise HTTPException(
            404,
            "Signal not found.",
        )

    try:
        history = manager.store.signal_history(signal_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc))

    if not history:
        raise HTTPException(
            404,
            f"No signal history found for signal {signal_id}.",
        )

    return {
        "signal_id": signal_id,
        "history": history,
    }


@app.get("/admin/trades")
async def trades(
    x_kings_token: str | None = Header(default=None),
):
    auth(x_kings_token)
    return manager.store.trades()


@app.get("/admin/performance")
async def performance(
    x_kings_token: str | None = Header(default=None),
):
    auth(x_kings_token)
    return manager.store.performance()


@app.get("/admin/dashboard")
async def dashboard(
    x_kings_token: str | None = Header(default=None),
):
    auth(x_kings_token)
    return {
        "open_trades": manager.store.trades(open_only=True),
        "recent_trades": manager.store.trades()[:20],
        "performance": manager.store.performance(),
        "active_signals": [
            row for row in manager.store.recent_signals()
            if row.get("lifecycle_status") in {"ACTIVE", "WATCHING"}
        ],
    }


@app.post("/admin/trades")
async def add_trade(
    body: TradeIn,
    x_kings_token: str | None = Header(default=None),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    auth(x_kings_token)

    try:
        validate_trade(
            body.symbol,
            body.side,
            body.entry_price,
            body.quantity,
            body.stop_price,
            body.targets,
        )

        trade_id = manager.store.add_trade(
            body.model_dump(),
            idempotency_key=idempotency_key,
        )

    except ValueError as exc:
        raise HTTPException(400, str(exc))

    trade = next((row for row in manager.store.trades() if row["id"] == trade_id), {})
    plain, rich_html = trade_event_message(
        trade,
        {"event_type": "USER_CONFIRMED_FILL", "price": body.entry_price, "quantity": body.quantity},
        activation=True,
    )
    dedupe_key = f"trade:{trade_id}:USER_CONFIRMED_FILL"
    sent = False
    if manager.store.claim_notification(dedupe_key):
        try:
            sent = await notify(
                plain,
                reply_markup=dashboard_keyboard(compact=True),
                rich_html=rich_html,
                parse_mode="HTML",
            )
        except TypeError:
            sent = await notify(plain)
        manager.store.complete_notification(dedupe_key, bool(sent))

    return {
        "trade_id": trade_id,
        "status": "OPEN",
        "execution_source": "USER_CONFIRMED",
        "telegram_notified": bool(sent),
    }


@app.post("/admin/trades/{trade_id}/events")
async def add_event(
    trade_id: int,
    body: EventIn,
    x_kings_token: str | None = Header(default=None),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    auth(x_kings_token)

    try:
        event_id = manager.store.event(
            trade_id,
            body.event_type,
            body.price,
            body.quantity,
            body.notes,
            idempotency_key=idempotency_key,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc))

    trade = next((row for row in manager.store.trades() if row["id"] == trade_id), {})
    events = manager.store.trade_events(trade_id)
    event = events[-1] if events else {
        "event_type": body.event_type,
        "price": body.price,
        "quantity": body.quantity,
    }
    plain, rich_html = trade_event_message(trade, event)
    dedupe_key = f"trade:{trade_id}:event:{event_id}"
    sent = False
    if manager.store.claim_notification(dedupe_key):
        try:
            sent = await notify(
                plain,
                reply_markup=dashboard_keyboard(compact=True),
                rich_html=rich_html,
                parse_mode="HTML",
            )
        except TypeError:
            sent = await notify(plain)
        manager.store.complete_notification(dedupe_key, bool(sent))

    return {
        "trade_id": trade_id,
        "event_recorded": True,
        "event_type": body.event_type,
        "event_id": event_id,
        "telegram_notified": bool(sent),
    }
