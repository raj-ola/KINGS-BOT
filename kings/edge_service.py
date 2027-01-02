"""Standalone HTTP service for the KINGS Edge Refiner.

Run this in a separate container from KINGS. The service reads only an
owner-approved PEIR JSON/JSONL export through a read-only mount and writes to
its own edge-data mount.
"""

from __future__ import annotations

import asyncio
import hmac
import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, Response

from .edge_refiner import REFINER_VERSION
from .edge_worker import EdgeRefinerWorker


log = logging.getLogger("kings.edge")


async def _runner(worker: EdgeRefinerWorker, stop: asyncio.Event) -> None:
    active_task: asyncio.Task | None = None
    active_cancel: threading.Event | None = None
    try:
        while not stop.is_set():
            if active_task is not None:
                if not active_task.done():
                    try:
                        await asyncio.wait_for(stop.wait(), timeout=worker.config.interval_seconds)
                    except asyncio.TimeoutError:
                        continue
                    break
                try:
                    active_task.result()
                except asyncio.CancelledError:
                    pass
                except Exception:
                    log.exception("Settled Edge Refiner worker task failed")
                active_task = None
                active_cancel = None

            active_cancel = threading.Event()
            active_task = asyncio.create_task(asyncio.to_thread(worker.run_once, active_cancel))
            try:
                result = await asyncio.wait_for(
                    asyncio.shield(active_task),
                    timeout=worker.config.run_timeout_seconds,
                )
                if result.get("status") == "FAILED":
                    log.error("Edge Refiner pass failed: %s", result.get("error_message"))
            except asyncio.TimeoutError:
                active_cancel.set()
                worker.mark_timeout(worker.config.run_timeout_seconds)
                log.error("Edge Refiner pass exceeded %ss; cooperative cancellation requested.", worker.config.run_timeout_seconds)
                try:
                    await asyncio.wait_for(asyncio.shield(active_task), timeout=5)
                except asyncio.TimeoutError:
                    log.error("Edge Refiner pass did not settle during the shutdown grace period; readiness remains degraded.")
                except Exception:
                    log.exception("Cancelled Edge Refiner pass failed while settling")
            except Exception:
                log.exception("Edge Refiner scheduler failure")

            try:
                await asyncio.wait_for(stop.wait(), timeout=worker.config.interval_seconds)
            except asyncio.TimeoutError:
                continue
    finally:
        if active_cancel is not None:
            active_cancel.set()
        if active_task is not None and not active_task.done():
            try:
                await asyncio.wait_for(asyncio.shield(active_task), timeout=5)
            except asyncio.TimeoutError:
                log.error("Edge Refiner pass did not settle during service shutdown; store remains open.")
            except Exception:
                log.exception("Edge Refiner pass failed during service shutdown")


@asynccontextmanager
async def lifespan(app: FastAPI):
    worker = EdgeRefinerWorker()
    stop = asyncio.Event()
    task = asyncio.create_task(_runner(worker, stop))
    app.state.edge_worker = worker
    try:
        yield
    finally:
        stop.set()
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
        if worker.wait_until_idle(timeout=5):
            worker.close()


app = FastAPI(
    title="KINGS Edge Engine",
    version=REFINER_VERSION,
    lifespan=lifespan,
)


def _worker(request: Request) -> EdgeRefinerWorker:
    worker = getattr(request.app.state, "edge_worker", None)
    if worker is None:
        raise HTTPException(503, "Edge Engine is starting")
    return worker


def _authorized_worker(request: Request) -> EdgeRefinerWorker:
    worker = _worker(request)
    expected = worker.config.api_token
    if not expected:
        raise HTTPException(503, "Edge API authentication is not configured")

    authorization = request.headers.get("authorization", "")
    token = ""
    if authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
    if not token:
        token = request.headers.get("x-kings-edge-api-token", "").strip()
    if not token or not hmac.compare_digest(token, expected):
        raise HTTPException(
            401,
            "Unauthorized",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return worker


@app.get("/live")
async def live(request: Request):
    worker = _worker(request)
    return {
        "status": "live",
        "service": worker.config.bot_name,
        "bot": "KINGS",
        "observation_only": True,
    }


@app.get("/ready")
async def ready(request: Request, response: Response):
    health = _authorized_worker(request).health()
    if not health["ready"]:
        response.status_code = 503
    return health


@app.get("/health")
async def health(request: Request, response: Response):
    snapshot = _authorized_worker(request).health()
    if not snapshot["ready"]:
        response.status_code = 503
    return {"status": "ok" if snapshot["ready"] else "degraded", **snapshot}


@app.get("/report")
async def report(request: Request):
    payload = _authorized_worker(request).latest_report()
    if payload is None:
        raise HTTPException(404, "No Edge Refiner report has completed yet")
    return payload
