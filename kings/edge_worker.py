"""Bounded recurring runner for the isolated KINGS Edge Refiner.

    The worker has one input (a read-only PEIR JSON/JSONL export) and two
    outputs (its own evidence database and latest report files). It deliberately
does not import KINGS manager, strategy, execution, or deployment modules.
"""

from __future__ import annotations

import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .edge_refiner import EdgeRefiner, EdgeRefinerConfig, utc_now


class EdgeRunCancelled(RuntimeError):
    """Raised when a timed-out pass is asked to stop before publishing output."""


def _age_seconds(value: str | None) -> float | None:
    if not value:
        return None
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return max(0.0, (datetime.now(timezone.utc) - stamp.astimezone(timezone.utc)).total_seconds())


class EdgeRefinerWorker:
    """Single-flight, recurring Edge Refiner runner with durable run health."""

    def __init__(
        self,
        config: EdgeRefinerConfig | None = None,
        refiner: EdgeRefiner | None = None,
    ) -> None:
        self.config = config or EdgeRefinerConfig.from_env()
        self.refiner = refiner or EdgeRefiner(self.config)
        self._run_lock = threading.Lock()
        self._state_lock = threading.RLock()
        self._process_started_at = utc_now()
        self._running = False
        self._last_run: dict[str, Any] | None = None
        self._consecutive_failures = 0

    def run_once(self, cancel_event: threading.Event | None = None) -> dict[str, Any]:
        """Collect one batch and write one latest-only report.

        A concurrent invocation is skipped rather than queued.  This keeps a
        slow or blocked export read from creating a backlog or duplicate work.
        """
        if not self._run_lock.acquire(blocking=False):
            return {"status": "SKIPPED_OVERLAP", "observation_only": True}

        started_at = utc_now()
        started_clock = time.perf_counter()
        with self._state_lock:
            self._running = True
        source = Path(self.config.peir_export_path).resolve()
        dataset_id = "peir-edge-export"
        try:
            if cancel_event and cancel_event.is_set():
                raise EdgeRunCancelled("Edge Refiner pass cancelled before collection")
            if not source.is_file():
                raise FileNotFoundError("PEIR read-only JSON/JSONL export is unavailable")
            if source.suffix.lower() not in {".json", ".jsonl"}:
                raise ValueError("PEIR export must use .json or .jsonl")
            counts = self.refiner.ingest_peir_export(
                source,
                dataset_id=dataset_id,
                max_bytes=self.config.peir_export_max_bytes,
            )
            if cancel_event and cancel_event.is_set():
                raise EdgeRunCancelled("Edge Refiner pass cancelled before report publication")
            report = self.refiner.report()
            if cancel_event and cancel_event.is_set():
                raise EdgeRunCancelled("Edge Refiner pass cancelled before report publication")
            report_paths = self.refiner.write_reports(report)
            if cancel_event and cancel_event.is_set():
                raise EdgeRunCancelled("Edge Refiner pass cancelled before success recording")
            finished_at = utc_now()
            duration_ms = round((time.perf_counter() - started_clock) * 1000, 3)
            run_id = self.refiner.store.record_run(
                started_at=started_at,
                finished_at=finished_at,
                status="OK",
                duration_ms=duration_ms,
                source_path=str(source),
                dataset_id=dataset_id,
                ingested_count=int(counts.get("RECORDS", 0)),
                report_fingerprint=report.get("evidence_fingerprint"),
                retention_days=self.config.run_retention_days,
            )
            result = {
                "status": "OK",
                "observation_only": True,
                "run_id": run_id,
                "started_at": started_at,
                "finished_at": finished_at,
                "duration_ms": duration_ms,
                "ingested": counts,
                "source_kind": "PEIR_READ_ONLY_JSON_EXPORT",
                "evidence_fingerprint": report.get("evidence_fingerprint"),
                "report_json": str(report_paths[0]),
                "report_markdown": str(report_paths[1]),
            }
            with self._state_lock:
                self._last_run = result
                self._consecutive_failures = 0
            return result
        except Exception as exc:  # the service must remain alive for the next pass
            finished_at = utc_now()
            duration_ms = round((time.perf_counter() - started_clock) * 1000, 3)
            error_type = type(exc).__name__
            error_message = str(exc).strip()[:500] or error_type
            run_id = None
            try:
                run_id = self.refiner.store.record_run(
                    started_at=started_at,
                    finished_at=finished_at,
                    status="FAILED",
                    duration_ms=duration_ms,
                    source_path=str(source),
                    dataset_id=dataset_id,
                    error_type=error_type,
                    error_message=error_message,
                    retention_days=self.config.run_retention_days,
                )
            except Exception:
                # A broken evidence store is reported in memory; do not mask
                # the original failure or create a crash loop.
                pass
            result = {
                "status": "FAILED",
                "observation_only": True,
                "run_id": run_id,
                "started_at": started_at,
                "finished_at": finished_at,
                "duration_ms": duration_ms,
                "error_type": error_type,
                "error_message": error_message,
            }
            with self._state_lock:
                self._last_run = result
                self._consecutive_failures += 1
            return result
        finally:
            with self._state_lock:
                self._running = False
            self._run_lock.release()

    def mark_timeout(self, timeout_seconds: int) -> dict[str, Any]:
        """Immediately degrade readiness while cooperative cancellation settles."""
        result = {
            "status": "FAILED",
            "observation_only": True,
            "run_id": None,
            "error_type": "TimeoutError",
            "error_message": f"Edge Refiner pass exceeded {timeout_seconds}s",
        }
        with self._state_lock:
            self._last_run = result
            self._consecutive_failures += 1
        return result

    def health(self) -> dict[str, Any]:
        with self._state_lock:
            last_run = dict(self._last_run) if self._last_run else None
            running = self._running
            failures = self._consecutive_failures
        completed_at = last_run.get("finished_at") if last_run else None
        age = _age_seconds(completed_at)
        max_age = max(self.config.interval_seconds * 2, 600)
        ready = bool(last_run and last_run.get("status") == "OK" and age is not None and age <= max_age)
        return {
            "service": self.config.bot_name,
            "bot": "KINGS",
            "observation_only": True,
            "ready": ready,
            "running": running,
            "process_started_at": self._process_started_at,
            "last_run": last_run,
            "last_run_age_seconds": age,
            "max_ready_age_seconds": max_age,
            "consecutive_failures": failures,
            "source_kind": "PEIR_READ_ONLY_JSON_EXPORT",
            "peir_export_path": self.config.peir_export_path,
            "peir_export_max_bytes": self.config.peir_export_max_bytes,
            "evidence_db_path": self.config.evidence_db_path,
            "report_dir": self.config.report_dir,
            "interval_seconds": self.config.interval_seconds,
            "retention_days": self.config.run_retention_days,
            "single_flight": True,
            "no_peir_writes": True,
            "no_orders": True,
            "no_strategy_changes": True,
            "automatic_recommendations": False,
            "api_auth_configured": bool(self.config.api_token),
            "note": "Only a read-only PEIR JSON/JSONL export is consumed; reports never modify PEIR, KINGS strategy, risk, credentials, or execution state.",
        }

    def latest_report(self) -> dict[str, Any] | None:
        path = Path(self.config.report_dir) / "edge-refiner-latest.json"
        try:
            import json

            return json.loads(path.read_text(encoding="utf-8"))
        except (FileNotFoundError, OSError, ValueError):
            return None

    def wait_until_idle(self, timeout: float = 5.0) -> bool:
        acquired = self._run_lock.acquire(timeout=max(0.0, timeout))
        if not acquired:
            return False
        self._run_lock.release()
        return True

    def close(self) -> None:
        self.refiner.store.close()
