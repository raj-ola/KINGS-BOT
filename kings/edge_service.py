"""Standalone HTTP service for the KINGS Edge Refiner.

Run this in a separate container from KINGS.  The service reads the KINGS
database through a read-only mount and writes only to its own edge-data mount.
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, Response

from .edge_worker import EdgeRefinerWorker


log = logging.getLogger("kings.edge")


async def _runner(worker: EdgeRefinerWorker, stop: asyncio.Event) -> None:
    while not stop.is_set():
        try:
            result = await asyncio.wait_for(
                asyncio.to_thread(worker.run_once),
                timeout=worker.config.run_timeout_seconds,
            )
            if result.get("status") == "FAILED":
                log.error("Edge Refiner pass failed: %s", result.get("error_message"))
        except asyncio.TimeoutError:
            log.error("Edge Refiner pass exceeded %ss; overlap protection remains active.", worker.config.run_timeout_seconds)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Edge Refiner scheduler failure")

        try:
            await asyncio.wait_for(stop.wait(), timeout=worker.config.interval_seconds)
        except asyncio.TimeoutError:
            continue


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
    version="1.1.0",
    lifespan=lifespan,
)


def _worker(request: Request) -> EdgeRefinerWorker:
    worker = getattr(request.app.state, "edge_worker", None)
    if worker is None:
        raise HTTPException(503, "Edge Engine is starting")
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
    health = _worker(request).health()
    if not health["ready"]:
        response.status_code = 503
    return health


@app.get("/health")
async def health(request: Request, response: Response):
    snapshot = _worker(request).health()
    if not snapshot["ready"]:
        response.status_code = 503
    return {"status": "ok" if snapshot["ready"] else "degraded", **snapshot}


@app.get("/report")
async def report(request: Request):
    payload = _worker(request).latest_report()
    if payload is None:
        raise HTTPException(404, "No Edge Refiner report has completed yet")
    return payload
