"""Bounded recurring runner for the isolated KINGS Edge Refiner.

The worker has one input (the KINGS SQLite database opened read-only) and two
outputs (its own evidence database and latest report files).  It deliberately
does not import KINGS manager, strategy, execution, or deployment modules.
"""

from __future__ import annotations

import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .edge_refiner import EdgeRefiner, EdgeRefinerConfig, utc_now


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

    def run_once(self) -> dict[str, Any]:
        """Collect one batch and write one latest-only report.

        A concurrent invocation is skipped rather than queued.  This keeps a
        slow or blocked SQLite read from creating a backlog or duplicate work.
        """
        if not self._run_lock.acquire(blocking=False):
            return {"status": "SKIPPED_OVERLAP", "observation_only": True}

        started_at = utc_now()
        started_clock = time.perf_counter()
        with self._state_lock:
            self._running = True
        source = Path(self.config.source_db_path).resolve()
        dataset_id = "kings-sqlite"
        try:
            if not source.is_file():
                raise FileNotFoundError("KINGS source database is unavailable")
            counts = self.refiner.ingest_kings_sqlite(source, dataset_id=dataset_id)
            report = self.refiner.report()
            report_paths = self.refiner.write_reports(report)
            finished_at = utc_now()
            duration_ms = round((time.perf_counter() - started_clock) * 1000, 3)
            run_id = self.refiner.store.record_run(
                started_at=started_at,
                finished_at=finished_at,
                status="OK",
                duration_ms=duration_ms,
                source_path=str(source),
                dataset_id=dataset_id,
                ingested_count=sum(counts.values()),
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
            "source_db_path": self.config.source_db_path,
            "evidence_db_path": self.config.evidence_db_path,
            "report_dir": self.config.report_dir,
            "interval_seconds": self.config.interval_seconds,
            "note": "Reports and proposals never modify KINGS strategy, risk, credentials, or execution state.",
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
