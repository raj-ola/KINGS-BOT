import asyncio
import logging
import secrets
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from .config import settings
from .manager import KingsManager
from .models import SYMBOLS
from .trade_rules import validate_trade


logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO)
)

manager = KingsManager()
scheduler_task = None


async def scheduler():
    while True:
        try:
            await manager.scan()
        except Exception:
            logging.exception("KINGS scheduled scan failed")

        await asyncio.sleep(settings.scan_interval_seconds)


@asynccontextmanager
async def lifespan(app: FastAPI):
    global scheduler_task

    await manager.start()
    scheduler_task = asyncio.create_task(scheduler())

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

        await manager.close()


app = FastAPI(
    title="KINGS V1",
    version="1.0.0",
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
        "STOP_CONFIRMED",
        "FULL_TP_CONFIRMED",
        "CLOSED",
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


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "service": "kings-v1",
        "last_scan": manager.last_scan,
        "orderbook": manager.orderbook_health(),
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


@app.get("/admin/trades")
async def trades(
    x_kings_token: str | None = Header(default=None),
):
    auth(x_kings_token)
    return manager.store.trades()


@app.post("/admin/trades")
async def add_trade(
    body: TradeIn,
    x_kings_token: str | None = Header(default=None),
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

        trade_id = manager.store.add_trade(body.model_dump())

    except ValueError as exc:
        raise HTTPException(400, str(exc))

    return {
        "trade_id": trade_id,
        "status": "OPEN",
        "execution_source": "USER_CONFIRMED",
    }


@app.post("/admin/trades/{trade_id}/events")
async def add_event(
    trade_id: int,
    body: EventIn,
    x_kings_token: str | None = Header(default=None),
):
    auth(x_kings_token)

    try:
        manager.store.event(
            trade_id,
            body.event_type,
            body.price,
            body.quantity,
            body.notes,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc))

    return {
        "trade_id": trade_id,
        "event_recorded": True,
        "event_type": body.event_type,
    }
