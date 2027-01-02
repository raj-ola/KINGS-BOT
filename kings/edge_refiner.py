"""Isolated, observation-only Edge Refiner for KINGS.

This module deliberately has no imports from strategy, manager, execution, or
deployment code. Its recurring input is an owner-approved PEIR JSON/JSONL
export and it writes only to its own evidence database and report directory.
It cannot place, change, or cancel orders and it never edits KINGS
configuration. The explicit SQLite adapter is retained only for isolated,
one-shot diagnostics and is not part of the recurring service boundary.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import tempfile
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping

from .edge_contract import EdgeSnapshotValidation, validate_peir_edge_snapshot

REFINER_VERSION = "1.3.0"
EVIDENCE_SCHEMA_VERSION = "1.2"
APPROVED_SYMBOLS = {"NEARUSDT", "AAVEUSDT"}
APPROVED_DIRECTIONS = {"LONG", "SHORT"}
LIFECYCLE_EVENT_TYPES = (
    "GENERATED", "ACCEPTED_QUALIFIED", "REJECTED", "INVALIDATED",
    "EXPIRED", "MISSED", "NEAR_MISS",
)
OUTCOME_EVENT_TYPES = ("CONFIRMED_OUTCOME", "PAPER_OUTCOME")
HEALTH_EVENT_TYPES = (
    "PROVIDER_HEALTH", "STALE_INPUT", "PROVIDER_OBSERVATION",
    "RUNTIME_HEALTH", "RESTART", "SILENT_FAILURE",
)
PROPOSAL_FIELDS = (
    "bot_name", "refiner_version", "proposal_version", "baseline_version",
    "evidence_window", "dataset_ids", "dataset_hashes", "evidence_fingerprint",
    "observed_weakness", "supporting_metrics", "proposed_change",
    "affected_component", "expected_impact", "required_sample_size",
    "validation_plan", "leakage_checks", "risks", "rollback_plan",
    "approval_status", "created_at", "review_date", "expiry_date",
)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class EdgeRefinerConfig:
    source_db_path: str = "/data/kings.sqlite3"
    peir_export_path: str = "/peir-export/edge-performance.jsonl"
    peir_export_max_bytes: int = 8 * 1024 * 1024
    evidence_db_path: str = "/edge-data/evidence.sqlite3"
    report_dir: str = "/edge-data/reports"
    min_sample_size: int = 30
    stale_after_seconds: int = 90
    interval_seconds: int = 300
    run_timeout_seconds: int = 60
    run_retention_days: int = 30
    keep_report_history: bool = False
    bot_name: str = "kings-edge-refiner"
    api_token: str | None = None

    @classmethod
    def from_env(cls) -> "EdgeRefinerConfig":
        def integer(name: str, default: int, *, minimum: int = 1) -> int:
            try:
                value = int(os.getenv(name, default))
            except (TypeError, ValueError):
                raise ValueError(f"{name} must be an integer")
            return value if value >= minimum else raise_value(name, minimum)

        return cls(
            source_db_path=os.getenv("KINGS_EDGE_SOURCE_DB", cls.source_db_path),
            peir_export_path=os.getenv("KINGS_EDGE_PEIR_EXPORT", cls.peir_export_path),
            peir_export_max_bytes=integer(
                "KINGS_EDGE_PEIR_EXPORT_MAX_BYTES", cls.peir_export_max_bytes, minimum=1024
            ),
            evidence_db_path=os.getenv("KINGS_EDGE_EVIDENCE_DB", cls.evidence_db_path),
            report_dir=os.getenv("KINGS_EDGE_REPORT_DIR", cls.report_dir),
            min_sample_size=integer("KINGS_EDGE_MIN_SAMPLE", cls.min_sample_size),
            stale_after_seconds=integer("KINGS_EDGE_STALE_SECONDS", cls.stale_after_seconds),
            interval_seconds=integer("KINGS_EDGE_INTERVAL_SECONDS", cls.interval_seconds, minimum=30),
            run_timeout_seconds=integer("KINGS_EDGE_RUN_TIMEOUT_SECONDS", cls.run_timeout_seconds, minimum=5),
            run_retention_days=integer("KINGS_EDGE_RUN_RETENTION_DAYS", cls.run_retention_days),
            keep_report_history=os.getenv("KINGS_EDGE_KEEP_REPORT_HISTORY", "false").lower() in {"1", "true", "yes"},
            bot_name=os.getenv("KINGS_EDGE_BOT_NAME", cls.bot_name),
            api_token=os.getenv("KINGS_EDGE_API_TOKEN") or None,
        )


def raise_value(name: str, minimum: int = 1) -> int:
    raise ValueError(f"{name} must be greater than or equal to {minimum}")


def _json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, default=str, separators=(",", ":"))


def _parse(value: Any, default: Any) -> Any:
    if isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(value or "")
    except (TypeError, json.JSONDecodeError):
        return default


def _event_id(event: Mapping[str, Any]) -> str:
    raw = _json({k: event.get(k) for k in sorted(event) if k != "event_id"})
    return hashlib.sha256(raw.encode()).hexdigest()


def _validity(event: Mapping[str, Any], *, stale_after_seconds: int) -> tuple[str, bool]:
    """Classify provider/input health without treating absent timestamps as fresh."""
    event_type = str(event.get("event_type", "")).upper()
    provider_observation = bool(event.get("provider")) and event_type in {
        "PROVIDER_HEALTH", "STALE_INPUT", "PROVIDER_OBSERVATION"
    }
    if not provider_observation:
        return "VALID", False
    payload = event.get("payload") if isinstance(event.get("payload"), Mapping) else {}
    status = str(event.get("status", payload.get("status", ""))).upper()
    missing = event.get("missing_inputs", payload.get("missing_inputs", [])) or []
    if status in {"FAILED", "FAILURE", "INCOMPLETE", "PARTIAL", "UNAVAILABLE", "MISSING", "STALE"}:
        return status, status == "STALE"
    if missing:
        return "INCOMPLETE", False
    freshness = event.get("freshness_seconds", payload.get("freshness_seconds"))
    try:
        if freshness is not None and float(freshness) > stale_after_seconds:
            return "STALE", True
    except (TypeError, ValueError):
        return "INCOMPLETE", False
    if freshness is None and not event.get("observed_at"):
        return "INCOMPLETE", False
    observed_at = event.get("observed_at")
    if observed_at:
        try:
            stamp = datetime.fromisoformat(str(observed_at).replace("Z", "+00:00"))
            if stamp.tzinfo is None:
                stamp = stamp.replace(tzinfo=timezone.utc)
            age = (datetime.now(timezone.utc) - stamp).total_seconds()
            if age > stale_after_seconds:
                return "STALE", True
        except ValueError:
            return "INCOMPLETE", False
    return "VALID", False


class EdgeEvidenceStore:
    """Separate append-only evidence and proposal store."""

    def __init__(self, path: str | Path, *, stale_after_seconds: int = 90):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(self.path), check_same_thread=False)
        self.stale_after_seconds = stale_after_seconds
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS evidence_events(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          event_id TEXT NOT NULL UNIQUE,
          schema_version TEXT NOT NULL,
          dataset_id TEXT NOT NULL,
          source_kind TEXT NOT NULL,
          source_id TEXT,
          event_type TEXT NOT NULL,
          symbol TEXT,
          direction TEXT,
          timeframe TEXT,
          setup_method TEXT,
          entry_price REAL,
          entry_low REAL,
          entry_high REAL,
          stop_price REAL,
          targets_json TEXT NOT NULL,
          invalidation REAL,
          lifecycle TEXT,
          outcome TEXT,
          regime TEXT,
          provider TEXT,
          paper_simulation INTEGER NOT NULL DEFAULT 0,
          observed_at TEXT,
          freshness_seconds REAL,
          latency_ms REAL,
          missing_inputs_json TEXT NOT NULL,
          payload_json TEXT NOT NULL,
          created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_edge_evidence_dimensions
          ON evidence_events(symbol,direction,timeframe,setup_method,event_type);
        CREATE TABLE IF NOT EXISTS proposals(
          proposal_id INTEGER PRIMARY KEY AUTOINCREMENT,
          proposal_json TEXT NOT NULL,
          created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS audit_log(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          action TEXT NOT NULL,
          event_id TEXT,
          proposal_id INTEGER,
          detail_json TEXT NOT NULL,
          created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS refiner_runs(
          run_id INTEGER PRIMARY KEY AUTOINCREMENT,
          started_at TEXT NOT NULL,
          finished_at TEXT,
          status TEXT NOT NULL,
          duration_ms REAL,
          source_path TEXT NOT NULL,
          dataset_id TEXT NOT NULL,
          ingested_count INTEGER NOT NULL DEFAULT 0,
          report_fingerprint TEXT,
          error_type TEXT,
          error_message TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_edge_refiner_runs_started
          ON refiner_runs(started_at);
        CREATE TABLE IF NOT EXISTS peir_snapshots(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          dataset_id TEXT NOT NULL,
          snapshot_id TEXT NOT NULL UNIQUE,
          raw_hash TEXT NOT NULL,
          source_bot TEXT,
          edge_id TEXT,
          edge_version TEXT,
          measured_at TEXT,
          validation_status TEXT NOT NULL,
          provenance_status TEXT NOT NULL,
          accepted INTEGER NOT NULL,
          source_cursor TEXT,
          normalized_json TEXT NOT NULL,
          validation_json TEXT NOT NULL,
          ingested_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_peir_snapshots_measured
          ON peir_snapshots(measured_at);
        """)
        self._ensure_column("evidence_events", "validity_status", "TEXT NOT NULL DEFAULT 'VALID'")
        self._ensure_column("evidence_events", "is_stale", "INTEGER NOT NULL DEFAULT 0")
        self.db.commit()

    def record_run(self, *, started_at: str, finished_at: str, status: str,
                   duration_ms: float, source_path: str, dataset_id: str,
                   ingested_count: int = 0, report_fingerprint: str | None = None,
                   error_type: str | None = None, error_message: str | None = None,
                   retention_days: int = 30) -> int:
        cur = self.db.execute(
            """
            INSERT INTO refiner_runs
              (started_at,finished_at,status,duration_ms,source_path,dataset_id,
               ingested_count,report_fingerprint,error_type,error_message)
            VALUES (?,?,?,?,?,?,?,?,?,?)
            """,
            (started_at, finished_at, status, duration_ms, source_path, dataset_id,
             int(ingested_count), report_fingerprint, error_type,
             (error_message or "")[:500] or None),
        )
        self.prune_retention(retention_days)
        return int(cur.lastrowid)

    def latest_run(self) -> dict[str, Any] | None:
        row = self.db.execute(
            "SELECT * FROM refiner_runs ORDER BY run_id DESC LIMIT 1"
        ).fetchone()
        return dict(row) if row else None

    def _ensure_column(self, table: str, column: str, definition: str) -> None:
        columns = {row["name"] for row in self.db.execute(f"PRAGMA table_info({table})")}
        if column not in columns:
            self.db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")

    def prune_retention(self, retention_days: int = 30) -> dict[str, int]:
        """Bound local evidence history without touching any source system."""
        if retention_days < 1:
            raise ValueError("retention_days must be at least 1")
        cutoff = datetime.now(timezone.utc).timestamp() - (retention_days * 86400)
        cutoff_iso = datetime.fromtimestamp(cutoff, timezone.utc).isoformat()
        deleted: dict[str, int] = {}
        for table, column in (
            ("evidence_events", "created_at"),
            ("peir_snapshots", "ingested_at"),
            ("proposals", "created_at"),
            ("refiner_runs", "started_at"),
            ("audit_log", "created_at"),
        ):
            cursor = self.db.execute(
                f"DELETE FROM {table} WHERE {column} < ?", (cutoff_iso,)
            )
            deleted[table] = cursor.rowcount
        self.db.commit()
        return deleted

    def append(self, event: Mapping[str, Any], *, dataset_id: str, source_kind: str,
               source_id: str | None = None) -> bool:
        event = dict(event)
        symbol = event.get("symbol")
        direction = event.get("direction", event.get("side"))
        if symbol is not None and symbol not in APPROVED_SYMBOLS:
            raise ValueError(f"Unapproved symbol: {symbol}")
        if direction is not None and direction not in APPROVED_DIRECTIONS:
            raise ValueError(f"Invalid direction: {direction}")
        validity_status, is_stale = _validity(event, stale_after_seconds=self.stale_after_seconds)
        event_id = event.get("event_id") or _event_id(event)
        values = (
            event_id, EVIDENCE_SCHEMA_VERSION, dataset_id, source_kind, source_id,
            event.get("event_type", "OBSERVATION"), symbol, direction,
            event.get("timeframe", event.get("engine")), event.get("setup_method", event.get("method")),
            event.get("entry_price"), event.get("entry_low"), event.get("entry_high"),
            event.get("stop_price", event.get("stop")), _json(event.get("targets", [])),
            event.get("invalidation", event.get("structural_invalidation")), event.get("lifecycle"),
            event.get("outcome"), event.get("regime"), event.get("provider"),
            int(bool(event.get("paper_simulation", False))), event.get("observed_at"),
            event.get("freshness_seconds"), event.get("latency_ms"),
            _json(event.get("missing_inputs", [])), _json(event), utc_now(),
        )
        cur = self.db.execute("""
          INSERT OR IGNORE INTO evidence_events
          (event_id,schema_version,dataset_id,source_kind,source_id,event_type,symbol,direction,
           timeframe,setup_method,entry_price,entry_low,entry_high,stop_price,targets_json,
           invalidation,lifecycle,outcome,regime,provider,paper_simulation,observed_at,
           freshness_seconds,latency_ms,missing_inputs_json,payload_json,created_at)
          VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, values)
        self.db.execute(
            "INSERT INTO audit_log(action,event_id,detail_json,created_at) VALUES(?,?,?,?)",
            ("EVIDENCE_APPEND" if cur.rowcount else "EVIDENCE_DUPLICATE", event_id,
             _json({"dataset_id": dataset_id, "source_kind": source_kind}), utc_now()),
        )
        self.db.execute(
            "UPDATE evidence_events SET validity_status=?,is_stale=? WHERE event_id=?",
            (validity_status, int(is_stale), event_id),
        )
        self.db.commit()
        return cur.rowcount == 1

    def events(self) -> list[dict[str, Any]]:
        return [dict(row) for row in self.db.execute("SELECT * FROM evidence_events ORDER BY id")]

    def ingest_peir_snapshot(
        self,
        snapshot: Mapping[str, Any],
        *,
        dataset_id: str,
        source_cursor: str | None = None,
    ) -> dict[str, Any]:
        """Validate and append one PEIR snapshot without overwriting history."""
        validation: EdgeSnapshotValidation = validate_peir_edge_snapshot(snapshot)
        existing = self.db.execute(
            "SELECT raw_hash FROM peir_snapshots WHERE snapshot_id=?",
            (validation.snapshot_key,),
        ).fetchone()
        if existing:
            action = "PEIR_SNAPSHOT_DUPLICATE" if existing["raw_hash"] == validation.raw_hash else "PEIR_SNAPSHOT_CONFLICT"
            self.db.execute(
                "INSERT INTO audit_log(action,event_id,detail_json,created_at) VALUES(?,?,?,?)",
                (action, validation.snapshot_key, _json({
                    "dataset_id": dataset_id,
                    "source_cursor": source_cursor,
                    "raw_hash": validation.raw_hash,
                }), utc_now()),
            )
            self.db.commit()
            return {"result": "DUPLICATE" if action.endswith("DUPLICATE") else "CONFLICT",
                    "snapshot_id": validation.snapshot_key, "validation": validation.as_dict()}

        self.db.execute(
            """
            INSERT INTO peir_snapshots
              (dataset_id,snapshot_id,raw_hash,source_bot,edge_id,edge_version,
               measured_at,validation_status,provenance_status,accepted,source_cursor,
               normalized_json,validation_json,ingested_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                dataset_id,
                validation.snapshot_key,
                validation.raw_hash,
                validation.normalized.get("source_bot"),
                validation.normalized.get("edge_id"),
                validation.normalized.get("edge_version"),
                validation.normalized.get("measured_at"),
                validation.validation_status,
                validation.provenance_status,
                int(validation.accepted),
                source_cursor,
                _json(validation.normalized),
                _json(validation.as_dict()),
                utc_now(),
            ),
        )
        self.db.execute(
            "INSERT INTO audit_log(action,event_id,detail_json,created_at) VALUES(?,?,?,?)",
            (
                "PEIR_SNAPSHOT_ACCEPT" if validation.accepted else "PEIR_SNAPSHOT_REJECT",
                validation.snapshot_key,
                _json({
                    "dataset_id": dataset_id,
                    "source_cursor": source_cursor,
                    "validation_status": validation.validation_status,
                    "provenance_status": validation.provenance_status,
                }),
                utc_now(),
            ),
        )
        self.db.commit()
        return {"result": "ACCEPTED" if validation.accepted else "REJECTED",
                "snapshot_id": validation.snapshot_key, "validation": validation.as_dict()}

    def peir_snapshot_summary(self) -> dict[str, Any]:
        rows = self.db.execute(
            "SELECT validation_status,provenance_status,accepted,COUNT(*) AS n "
            "FROM peir_snapshots GROUP BY validation_status,provenance_status,accepted"
        ).fetchall()
        fingerprint_rows = self.db.execute(
            "SELECT dataset_id,snapshot_id,raw_hash,source_bot,edge_id,edge_version,"
            "measured_at,validation_status,provenance_status,accepted,source_cursor,"
            "normalized_json,validation_json FROM peir_snapshots ORDER BY id"
        ).fetchall()
        snapshot_fingerprint = hashlib.sha256(
            _json([dict(row) for row in fingerprint_rows]).encode("utf-8")
        ).hexdigest()
        summary = {
            "total": self.db.execute("SELECT COUNT(*) FROM peir_snapshots").fetchone()[0],
            "unique_snapshot_ids": self.db.execute("SELECT COUNT(DISTINCT snapshot_id) FROM peir_snapshots").fetchone()[0],
            "groups": [dict(row) for row in rows],
            "dataset_ids": [row[0] for row in self.db.execute(
                "SELECT DISTINCT dataset_id FROM peir_snapshots ORDER BY dataset_id"
            ).fetchall()],
            "evidence_fingerprint": snapshot_fingerprint,
            "duplicate_count": self.db.execute(
                "SELECT COUNT(*) FROM audit_log WHERE action='PEIR_SNAPSHOT_DUPLICATE'"
            ).fetchone()[0],
            "conflict_count": self.db.execute(
                "SELECT COUNT(*) FROM audit_log WHERE action='PEIR_SNAPSHOT_CONFLICT'"
            ).fetchone()[0],
        }
        return summary

    def save_proposal(self, proposal: Mapping[str, Any]) -> int:
        missing = [field for field in PROPOSAL_FIELDS if field not in proposal]
        if missing:
            raise ValueError(f"Proposal missing required fields: {', '.join(missing)}")
        if proposal["approval_status"] not in {"PENDING_HUMAN", "APPROVED", "REJECTED", "EXPIRED"}:
            raise ValueError("approval_status is invalid")
        cur = self.db.execute(
            "INSERT INTO proposals(proposal_json,created_at) VALUES(?,?)",
            (_json(dict(proposal)), utc_now()),
        )
        proposal_id = int(cur.lastrowid)
        self.db.execute(
            "INSERT INTO audit_log(action,proposal_id,detail_json,created_at) VALUES(?,?,?,?)",
            ("PROPOSAL_CREATED", proposal_id, _json({"approval_status": proposal["approval_status"]}), utc_now()),
        )
        self.db.commit()
        return proposal_id

    def close(self) -> None:
        self.db.close()


class KingsSQLiteReader:
    """Read-only adapter for the known KINGS SQLite evidence tables.

    The adapter owns the source connection so the refiner cannot accidentally
    reuse its writable evidence connection for KINGS state.  SQLite's
    ``mode=ro`` URI and ``query_only`` pragma provide two independent guards
    against source writes.
    """

    def __init__(self, path: str | Path):
        self.path = Path(path).resolve()
        self.connection = sqlite3.connect(
            f"file:{self.path}?mode=ro", uri=True,
        )
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA query_only=ON")
        if self.connection.execute("PRAGMA query_only").fetchone()[0] != 1:
            self.connection.close()
            raise RuntimeError("KINGS SQLite source is not query-only")

    def has_table(self, name: str) -> bool:
        return self.connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
            (name,),
        ).fetchone() is not None

    def columns(self, name: str) -> set[str]:
        if not self.has_table(name):
            return set()
        return {row[1] for row in self.connection.execute(f"PRAGMA table_info({name})")}

    def rows(self, query: str, parameters: tuple[Any, ...] = ()) -> Iterable[sqlite3.Row]:
        return self.connection.execute(query, parameters)

    def close(self) -> None:
        self.connection.close()


class EdgeRefiner:
    """Observation-only collector/report builder.

    The recurring worker uses the PEIR JSON/JSONL export path. The KINGS
    SQLite adapter remains available for explicit one-shot diagnostics only.
    """

    def __init__(self, config: EdgeRefinerConfig | None = None, store: EdgeEvidenceStore | None = None):
        self.config = config or EdgeRefinerConfig.from_env()
        self.store = store or EdgeEvidenceStore(
            self.config.evidence_db_path,
            stale_after_seconds=self.config.stale_after_seconds,
        )

    def ingest_records(self, records: Iterable[Mapping[str, Any]], *, dataset_id: str,
                       source_kind: str = "supplied_evidence") -> dict[str, int]:
        counts = Counter()
        for record in records:
            self.store.append(record, dataset_id=dataset_id, source_kind=source_kind,
                              source_id=str(record.get("source_id")) if record.get("source_id") is not None else None)
            counts[record.get("event_type", "OBSERVATION")] += 1
        return dict(counts)

    def ingest_peir_snapshots(
        self,
        records: Iterable[Mapping[str, Any]],
        *,
        dataset_id: str = "peir-edge-performance",
        source_cursor: str | None = None,
    ) -> dict[str, int]:
        """Ingest a supplied read-only PEIR projection into local evidence."""
        counts = Counter()
        for record in records:
            result = self.store.ingest_peir_snapshot(
                record, dataset_id=dataset_id, source_cursor=source_cursor,
            )
            counts[result["result"]] += 1
        return dict(counts)

    def ingest_peir_export(
        self,
        export_path: str | Path,
        *,
        dataset_id: str = "peir-edge-export",
        source_cursor_prefix: str = "export-row",
        max_bytes: int = 8 * 1024 * 1024,
    ) -> dict[str, Any]:
        """Ingest a bounded JSON or JSONL PEIR export from a read-only file.

        The export is parsed locally; this method performs no network access.
        A top-level list, one snapshot object, or ``{"snapshots": [...]}`` is
        accepted. Unknown fields are not persisted, but the complete supplied
        record is represented by the raw input hash.
        """
        path = Path(export_path).resolve()
        size = path.stat().st_size
        if size > max_bytes:
            raise ValueError(f"PEIR export exceeds the {max_bytes}-byte limit")
        text = path.read_text(encoding="utf-8")
        try:
            payload = json.loads(text)
        except json.JSONDecodeError:
            records = []
            for line_number, line in enumerate(text.splitlines(), start=1):
                if not line.strip():
                    continue
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError as exc:
                    raise ValueError(f"invalid JSONL at line {line_number}") from exc
        else:
            if isinstance(payload, dict) and isinstance(payload.get("snapshots"), list):
                records = payload["snapshots"]
            elif isinstance(payload, list):
                records = payload
            else:
                records = [payload]
        if not all(isinstance(record, Mapping) for record in records):
            raise ValueError("PEIR export must contain snapshot objects")
        if not records:
            raise ValueError("PEIR export contains no snapshot records")

        counts = Counter()
        for index, record in enumerate(records):
            result = self.store.ingest_peir_snapshot(
                record,
                dataset_id=dataset_id,
                source_cursor=f"{source_cursor_prefix}:{index}",
            )
            counts[result["result"]] += 1
        counts["RECORDS"] = len(records)
        rejected = int(counts.get("REJECTED", 0))
        conflicts = int(counts.get("CONFLICT", 0))
        if rejected or conflicts:
            problems = []
            if rejected:
                problems.append(f"{rejected} rejected snapshot(s)")
            if conflicts:
                problems.append(f"{conflicts} conflicting snapshot(s)")
            raise ValueError("PEIR export failed closed validation: " + ", ".join(problems))
        return {
            **dict(counts),
            "source_path": str(path),
            "source_hash": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        }

    def ingest_kings_sqlite(self, source_path: str | Path, *, dataset_id: str = "kings-sqlite") -> dict[str, int]:
        """Read known KINGS tables without opening them for writes."""
        source = KingsSQLiteReader(source_path)
        counts = Counter()
        try:
            if source.has_table("signals"):
                signal_columns = source.columns("signals")
                lifecycle_column = "lifecycle_status" if "lifecycle_status" in signal_columns else None
                signal_filter = "WHERE COALESCE(lifecycle_status,'ACTIVE')!='SUPERSEDED'" if lifecycle_column else ""
                for row in source.rows(f"SELECT * FROM signals {signal_filter}"):
                    raw = dict(row); payload = _parse(raw.get("payload"), {})
                    base = {**payload, "symbol": raw.get("symbol"), "side": raw.get("side"),
                            "method": raw.get("method"), "lifecycle": raw.get("lifecycle_status"),
                            "source_id": f"signal:{raw['id']}", "timeframe": payload.get("engine"),
                            "observed_at": raw.get("updated_at") or raw.get("created_at")}
                    event_type = "GENERATED"
                    if payload.get("grade") or payload.get("status") == "ACTIONABLE_SIGNAL":
                        event_type = "ACCEPTED_QUALIFIED"
                    self.store.append({**base, "event_type": event_type}, dataset_id=dataset_id, source_kind="kings_signals", source_id=f"signal:{raw['id']}")
                    counts[event_type] += 1
                    if raw.get("lifecycle_status") in {"INVALIDATED", "EXPIRED", "MISSED", "NEAR_MISS", "REJECTED"}:
                        event_type = str(raw["lifecycle_status"])
                        self.store.append({**base, "event_type": event_type}, dataset_id=dataset_id, source_kind="kings_signal_lifecycle", source_id=f"signal:{raw['id']}:{event_type}")
                        counts[event_type] += 1
            if source.has_table("signal_events"):
                event_columns = source.columns("signal_events")
                if {"id", "event_type", "created_at"}.issubset(event_columns):
                    snapshot_column = "snapshot_json" if "snapshot_json" in event_columns else None
                    signal_event_query = "SELECT * FROM signal_events ORDER BY id"
                    for row in source.rows(signal_event_query):
                        snapshot = _parse(row[snapshot_column], {}) if snapshot_column else {}
                        event_type = {"CREATED": "GENERATED"}.get(str(row["event_type"]), str(row["event_type"]))
                        mapped = {**snapshot, "event_type": event_type, "source_id": f"signal_event:{row['id']}",
                                  "lifecycle": snapshot.get("lifecycle_status"), "observed_at": row["created_at"]}
                        self.store.append(mapped, dataset_id=dataset_id, source_kind="kings_signal_events", source_id=f"signal_event:{row['id']}")
                        counts[event_type] += 1
            if source.has_table("trades"):
                for row in source.rows("SELECT * FROM trades"):
                    raw = dict(row); snapshot = _parse(raw.get("source_signal_snapshot"), {})
                    event = {**snapshot, **raw, "direction": raw.get("side"), "event_type": "PAPER_OUTCOME" if raw.get("paper_simulation") else "CONFIRMED_OUTCOME",
                             "outcome": raw.get("outcome"), "source_id": f"trade:{raw['id']}", "setup_method": raw.get("source_signal_method") or snapshot.get("method"),
                             "timeframe": raw.get("engine") or snapshot.get("engine")}
                    self.store.append(event, dataset_id=dataset_id, source_kind="kings_trades", source_id=f"trade:{raw['id']}")
                    counts[event["event_type"]] += 1
            if source.has_table("scan_runs"):
                scan_columns = source.columns("scan_runs")
                if {"id", "status"}.issubset(scan_columns):
                    for row in source.rows("SELECT * FROM scan_runs ORDER BY id"):
                        raw = dict(row); summary = _parse(raw.get("summary"), {})
                        self.store.append({"event_type": "RUNTIME_HEALTH", "observed_at": raw.get("finished_at") or raw.get("started_at"),
                                          "payload": summary, "status": raw.get("status"),
                                          "missing_inputs": summary.get("missing_inputs", [])}, dataset_id=dataset_id,
                                          source_kind="kings_scan_runs", source_id=f"scan:{raw['id']}")
                        counts["RUNTIME_HEALTH"] += 1
                        for provider, status in (summary.get("providers") or {}).items():
                            self.store.append({"event_type": "PROVIDER_HEALTH", "provider": provider, "status": status,
                                              "observed_at": raw.get("finished_at"), "payload": {"status": status}},
                                             dataset_id=dataset_id, source_kind="kings_scan_provider", source_id=f"scan:{raw['id']}:{provider}")
                            counts["PROVIDER_HEALTH"] += 1
            if source.has_table("notification_deliveries"):
                notification_columns = source.columns("notification_deliveries")
                if "dedupe_key" in notification_columns:
                    for row in source.rows("SELECT * FROM notification_deliveries"):
                        raw = dict(row)
                        self.store.append({"event_type": "ALERT_DELIVERY", "outcome": raw.get("status"), "observed_at": raw.get("sent_at") or raw.get("created_at"),
                                          "payload": raw}, dataset_id=dataset_id, source_kind="kings_notifications", source_id=f"notification:{raw['dedupe_key']}")
                        counts["ALERT_DELIVERY"] += 1
            return dict(counts)
        finally:
            source.close()

    def _metric_rows(self, events: list[dict[str, Any]]) -> list[dict[str, Any]]:
        dimensions = (
            "execution_class", "symbol", "direction", "timeframe",
            "setup_method", "regime", "provider",
        )
        provider_events = [event for event in events if event["event_type"] in {"PROVIDER_HEALTH", "STALE_INPUT", "PROVIDER_OBSERVATION"}]
        health_issues = sorted({
            event.get("validity_status", "INCOMPLETE")
            for event in provider_events
            if event.get("validity_status", "INCOMPLETE") != "VALID"
        })
        grouped: dict[tuple[Any, ...], list[dict[str, Any]]] = defaultdict(list)
        for event in events:
            if event["event_type"] not in {"CONFIRMED_OUTCOME", "PAPER_OUTCOME", "ACCEPTED_QUALIFIED", "INVALIDATED", "EXPIRED", "MISSED", "NEAR_MISS"}:
                continue
            event_type = event.get("event_type")
            execution_class = (
                "CONFIRMED" if event_type == "CONFIRMED_OUTCOME"
                else "PAPER" if event_type == "PAPER_OUTCOME"
                else "OBSERVATION"
            )
            values = {"execution_class": execution_class, **event}
            grouped[tuple(values.get(d) or "UNKNOWN" for d in dimensions)].append(event)
        rows = []
        for key, group in sorted(grouped.items(), key=lambda item: tuple(map(str, item[0]))):
            outcomes = [e for e in group if e.get("event_type") in {"CONFIRMED_OUTCOME", "PAPER_OUTCOME"} and e.get("outcome")]
            wins = sum(e.get("outcome") == "WIN" for e in outcomes)
            losses = sum(e.get("outcome") == "LOSS" for e in outcomes)
            sample = len(outcomes)
            rows.append({**dict(zip(dimensions, key)), "evidence_count": len(group), "outcome_sample": sample,
                         "wins": wins, "losses": losses, "win_rate": (wins / sample if sample else None),
                         "input_health_issues": health_issues,
                         "insufficient_evidence": sample < self.config.min_sample_size or bool(health_issues),
                         "classification": "INSUFFICIENT_EVIDENCE" if sample < self.config.min_sample_size or health_issues else "OBSERVATION_ONLY"})
        return rows

    @staticmethod
    def _finite_float(value: Any) -> float | None:
        try:
            result = float(value)
        except (TypeError, ValueError, OverflowError):
            return None
        return result if result == result and abs(result) != float("inf") else None

    @staticmethod
    def _wilson_interval(wins: int, sample: int) -> tuple[float | None, float | None]:
        if sample <= 0:
            return None, None
        z = 1.96
        proportion = wins / sample
        denominator = 1 + (z * z / sample)
        centre = (proportion + (z * z / (2 * sample))) / denominator
        spread = z * ((proportion * (1 - proportion) / sample + z * z / (4 * sample * sample)) ** 0.5) / denominator
        return max(0.0, centre - spread), min(1.0, centre + spread)

    @classmethod
    def _outcome_record(cls, event: Mapping[str, Any]) -> dict[str, Any] | None:
        payload = _parse(event.get("payload_json"), {})
        if not isinstance(payload, dict):
            payload = {}
        outcome = str(event.get("outcome") or payload.get("outcome") or "").upper()
        if outcome not in {"WIN", "LOSS", "BREAKEVEN"}:
            return None
        entry = cls._finite_float(payload.get("entry_price", event.get("entry_price")))
        stop = cls._finite_float(payload.get("initial_stop_price", payload.get("stop_price", event.get("stop_price"))))
        quantity = cls._finite_float(payload.get("quantity"))
        pnl = cls._finite_float(payload.get("realized_pnl"))
        risk = abs(entry - stop) * quantity if entry is not None and stop is not None and quantity is not None else None
        gross_r = pnl / risk if pnl is not None and risk and risk > 0 else None
        snapshot = _parse(payload.get("source_signal_snapshot"), {})
        if not isinstance(snapshot, dict):
            snapshot = {}
        return {
            "execution_class": "PAPER" if event.get("event_type") == "PAPER_OUTCOME" else "CONFIRMED",
            "symbol": event.get("symbol") or payload.get("symbol") or "UNKNOWN",
            "direction": event.get("direction") or payload.get("side") or "UNKNOWN",
            "timeframe": event.get("timeframe") or payload.get("engine") or snapshot.get("engine") or "UNKNOWN",
            "setup_method": event.get("setup_method") or payload.get("source_signal_method") or snapshot.get("method") or "UNKNOWN",
            "regime": event.get("regime") or payload.get("regime") or snapshot.get("regime") or "UNKNOWN",
            "grade": payload.get("grade") or snapshot.get("grade") or "UNKNOWN",
            "outcome": outcome,
            "gross_r": gross_r,
            "source_id": event.get("source_id"),
        }

    @classmethod
    def _summarize_calibration(cls, records: list[dict[str, Any]]) -> dict[str, Any]:
        sample = len(records)
        wins = sum(record["outcome"] == "WIN" for record in records)
        losses = sum(record["outcome"] == "LOSS" for record in records)
        breakeven = sum(record["outcome"] == "BREAKEVEN" for record in records)
        r_values = [record["gross_r"] for record in records if record["gross_r"] is not None]
        positive = sum(value for value in r_values if value > 0)
        negative = abs(sum(value for value in r_values if value < 0))
        cumulative = 0.0
        peak = 0.0
        drawdown = 0.0
        for value in r_values:
            cumulative += value
            peak = max(peak, cumulative)
            drawdown = max(drawdown, peak - cumulative)
        interval_low, interval_high = cls._wilson_interval(wins, sample)
        return {
            "sample_size": sample,
            "wins": wins,
            "losses": losses,
            "breakeven": breakeven,
            "win_rate": wins / sample if sample else None,
            "win_rate_wilson_95_low": interval_low,
            "win_rate_wilson_95_high": interval_high,
            "gross_r_sample_size": len(r_values),
            "gross_expectancy_r": sum(r_values) / len(r_values) if r_values else None,
            "gross_profit_factor": positive / negative if negative else None,
            "max_drawdown_r": drawdown if r_values else None,
        }

    def _calibration_report(self, events: list[dict[str, Any]]) -> dict[str, Any]:
        records = [
            record for event in events
            if event.get("event_type") in OUTCOME_EVENT_TYPES
            for record in [self._outcome_record(event)]
            if record is not None
        ]
        dimensions = ("execution_class", "symbol", "direction", "timeframe", "setup_method", "regime", "grade")
        grouped: dict[tuple[Any, ...], list[dict[str, Any]]] = defaultdict(list)
        for record in records:
            grouped[tuple(record.get(d) or "UNKNOWN" for d in dimensions)].append(record)
        rows = []
        for key, group in sorted(grouped.items(), key=lambda item: tuple(map(str, item[0]))):
            stats = self._summarize_calibration(group)
            stats.update(dict(zip(dimensions, key)))
            stats["classification"] = (
                "CALIBRATED"
                if stats["sample_size"] >= self.config.min_sample_size
                and stats["gross_r_sample_size"] >= self.config.min_sample_size
                else "INSUFFICIENT_EVIDENCE"
            )
            rows.append(stats)

        confirmed = [record for record in records if record["execution_class"] == "CONFIRMED"]
        symbols = {}
        for symbol in sorted({record["symbol"] for record in confirmed}):
            directions = {record["direction"] for record in confirmed if record["symbol"] == symbol}
            symbols[symbol] = {
                "directions_present": sorted(directions),
                "status": "BOTH_DIRECTIONS_PRESENT" if directions == APPROVED_DIRECTIONS else (
                    "MISSING_LONG" if "LONG" not in directions else "MISSING_SHORT"
                ),
            }
        return {
            "method": "descriptive_outcome_calibration",
            "probability_calibration_available": False,
            "minimum_sample_size": self.config.min_sample_size,
            "rows": rows,
            "confirmed_outcome_count": len(confirmed),
            "paper_outcome_count": len(records) - len(confirmed),
            "long_short_coverage": symbols,
            "no_strategy_changes": True,
        }

    @staticmethod
    def _count_by(values: Iterable[Any]) -> dict[str, int]:
        return dict(sorted(Counter(str(value or "UNKNOWN") for value in values).items()))

    def _deterministic_summary(self, events: list[dict[str, Any]]) -> dict[str, Any]:
        """Return auditable counts without inferring absent lifecycle evidence."""
        lifecycle = {
            name: sum(event["event_type"] == name for event in events)
            for name in LIFECYCLE_EVENT_TYPES
        }
        outcomes = {
            name: sum(event["event_type"] == name for event in events)
            for name in OUTCOME_EVENT_TYPES
        }
        direction_summary: dict[str, dict[str, Any]] = {}
        for direction in sorted(APPROVED_DIRECTIONS):
            selected = [event for event in events if event.get("direction") == direction]
            directional_outcomes = [
                event for event in selected
                if event["event_type"] in OUTCOME_EVENT_TYPES and event.get("outcome")
            ]
            wins = sum(event.get("outcome") == "WIN" for event in directional_outcomes)
            losses = sum(event.get("outcome") == "LOSS" for event in directional_outcomes)
            direction_summary[direction] = {
                "event_count": len(selected),
                "lifecycle_counts": {
                    name: sum(event["event_type"] == name for event in selected)
                    for name in LIFECYCLE_EVENT_TYPES
                },
                "confirmed_outcomes": sum(event["event_type"] == "CONFIRMED_OUTCOME" for event in selected),
                "paper_outcomes": sum(event["event_type"] == "PAPER_OUTCOME" for event in selected),
                "wins": wins,
                "losses": losses,
                "resolved_outcomes": len(directional_outcomes),
                "win_rate": wins / len(directional_outcomes) if directional_outcomes else None,
            }

        provider_events = [event for event in events if event["event_type"] in {
            "PROVIDER_HEALTH", "STALE_INPUT", "PROVIDER_OBSERVATION"
        }]
        freshness_values = [
            float(event["freshness_seconds"])
            for event in provider_events
            if event.get("freshness_seconds") is not None
        ]
        latency_values = [
            float(event["latency_ms"])
            for event in provider_events
            if event.get("latency_ms") is not None
        ]
        health_statuses = []
        for event in provider_events:
            payload = _parse(event.get("payload_json"), {})
            health_statuses.append(event.get("status") or payload.get("status"))
        alert_events = [event for event in events if event["event_type"] == "ALERT_DELIVERY"]
        runtime_events = [event for event in events if event["event_type"] in {"RUNTIME_HEALTH", "RESTART", "SILENT_FAILURE"}]

        return {
            "lifecycle_counts": lifecycle,
            "outcome_event_counts": outcomes,
            "direction_summary": direction_summary,
            "provider_health": {
                "observation_count": len(provider_events),
                "status_counts": self._count_by(health_statuses),
                "freshness_observation_count": len(freshness_values),
                "freshness_seconds_min": min(freshness_values) if freshness_values else None,
                "freshness_seconds_max": max(freshness_values) if freshness_values else None,
                "latency_observation_count": len(latency_values),
                "latency_ms_min": min(latency_values) if latency_values else None,
                "latency_ms_max": max(latency_values) if latency_values else None,
                "missing_input_event_count": sum(bool(event.get("missing_inputs_json") not in (None, "", "[]")) for event in provider_events),
                "invalid_or_stale_count": sum(
                    event.get("validity_status") in {"STALE", "FAILED", "FAILURE", "INCOMPLETE", "PARTIAL", "UNAVAILABLE", "MISSING"}
                    for event in provider_events
                ),
            },
            "alert_delivery": {
                "event_count": len(alert_events),
                "status_counts": self._count_by(event.get("outcome") for event in alert_events),
                "failure_count": sum(str(event.get("outcome", "")).upper() in {"FAILED", "FAILURE", "ERROR"} for event in alert_events),
            },
            "runtime_health": {
                "event_count": len(runtime_events),
                "event_type_counts": self._count_by(event["event_type"] for event in runtime_events),
                "failure_count": sum(event["event_type"] in {"SILENT_FAILURE"} for event in runtime_events),
            },
        }

    def report(self, *, evidence_window: str = "all") -> dict[str, Any]:
        events = self.store.events()
        peir_intake = self.store.peir_snapshot_summary()
        counts = Counter(event["event_type"] for event in events)
        metrics = self._metric_rows(events)
        calibration = self._calibration_report(events)
        summary = self._deterministic_summary(events)
        dataset_hashes: dict[str, str] = {}
        for dataset_id in sorted({event["dataset_id"] for event in events}):
            dataset_events = [event for event in events if event["dataset_id"] == dataset_id]
            dataset_hashes[dataset_id] = hashlib.sha256(
                _json(dataset_events).encode("utf-8")
            ).hexdigest()
        evidence_fingerprint = hashlib.sha256(_json({
            "events": events,
            "peir_snapshot_fingerprint": peir_intake["evidence_fingerprint"],
        }).encode("utf-8")).hexdigest()
        explicit = dict(counts)
        for name in (*LIFECYCLE_EVENT_TYPES, *OUTCOME_EVENT_TYPES, *HEALTH_EVENT_TYPES, "ALERT_DELIVERY"):
            explicit.setdefault(name, 0)
        unavailable = [name for name in (
            "REJECTED", "MISSED", "NEAR_MISS", "PAPER_OUTCOME", "CONFIRMED_OUTCOME",
        ) if not counts.get(name)]
        report = {
            "report_schema_version": EVIDENCE_SCHEMA_VERSION, "refiner_version": REFINER_VERSION,
            "proposal_version": "1.0.0", "baseline_version": "UNPINNED",
            "observation_only": True, "evidence_window": evidence_window,
            "approved_symbols": sorted(APPROVED_SYMBOLS), "directions": ["LONG", "SHORT"],
            "dataset_ids": sorted({e["dataset_id"] for e in events} | set(peir_intake["dataset_ids"])),
            "dataset_hashes": {
                **dataset_hashes,
                **({"peir_snapshots": peir_intake["evidence_fingerprint"]} if peir_intake["total"] else {}),
            },
            "evidence_fingerprint": evidence_fingerprint,
            "event_counts": explicit,
            "peir_snapshot_intake": peir_intake,
            "collection_mode": "PEIR_READ_ONLY_JSON_EXPORT",
            "retention_days": self.config.run_retention_days,
            "automatic_recommendations": False,
            "deterministic_summary": summary,
            "event_coverage": {"unavailable_in_source": unavailable}, "metrics": metrics,
            "calibration": calibration,
            "freshness_protection": {
                "stale_after_seconds": self.config.stale_after_seconds,
                "stale_provider_observations": sum(event.get("validity_status") == "STALE" for event in events),
                "invalid_provider_observations": sum(event.get("validity_status") in {"STALE", "FAILED", "FAILURE", "INCOMPLETE", "PARTIAL", "UNAVAILABLE", "MISSING"} for event in events),
            },
            "insufficient_evidence": not any(
                row["outcome_sample"] >= self.config.min_sample_size
                and not row["insufficient_evidence"]
                for row in metrics
            ),
            "profitability_claim": False,
            "limitations": ["Manual fills are distinct from observed price touches.", "Small samples cannot establish profitability.", "Missing source fields are reported as unavailable, not inferred."],
        }
        return report

    def build_proposal(self, report: Mapping[str, Any], *, observed_weakness: str,
                       proposed_change: str, affected_component: str,
                       review_date: str, expiry_date: str) -> dict[str, Any]:
        sample = max(self.config.min_sample_size, 30)
        return {"bot_name": self.config.bot_name, "refiner_version": REFINER_VERSION,
                "proposal_version": "1.0.0",
                "baseline_version": report.get("baseline_version", "UNPINNED"),
                "evidence_window": report.get("evidence_window", "all"),
                "dataset_ids": report.get("dataset_ids", []),
                "dataset_hashes": report.get("dataset_hashes", {}),
                "evidence_fingerprint": report.get("evidence_fingerprint"),
                "observed_weakness": observed_weakness,
                "supporting_metrics": report.get("metrics", []), "proposed_change": proposed_change,
                "affected_component": affected_component, "expected_impact": "To be measured in a forward observation/paper cohort; no guarantee of improvement.",
                "required_sample_size": sample,
                "validation_plan": ["Freeze baseline", "Run forward/out-of-sample observation", "Compare pre-registered metrics", "Human review before any change"],
                "leakage_checks": ["Use only data available at signal timestamp", "Separate train/evaluation windows", "Exclude post-entry fields from qualification"],
                "risks": ["Overfitting", "Regime dependence", "Selection bias", "Insufficient data"],
                "rollback_plan": {"trigger": "Any pre-registered degradation or leakage finding", "action": "Reject proposal and retain current KINGS configuration", "owner": "Human reviewer", "reversible": True},
                "approval_status": "PENDING_HUMAN", "created_at": utc_now(), "review_date": review_date, "expiry_date": expiry_date}

    def write_reports(self, report: Mapping[str, Any], *, proposal: Mapping[str, Any] | None = None) -> tuple[Path, Path]:
        directory = Path(self.config.report_dir); directory.mkdir(parents=True, exist_ok=True)
        json_path = directory / "edge-refiner-latest.json"
        md_path = directory / "edge-refiner-latest.md"
        payload = dict(report)
        if proposal is not None: payload["proposal"] = dict(proposal)
        json_content = json.dumps(payload, indent=2, sort_keys=True) + "\n"
        lines = ["# KINGS Edge Refiner report", "", f"- Refiner version: `{REFINER_VERSION}`", "- Observation-only: `true`", f"- Datasets: {', '.join(report.get('dataset_ids', [])) or 'none'}", "- Profitability claim: `false`", "", "## Evidence", ""]
        lines += [f"- {key}: {value}" for key, value in report.get("event_counts", {}).items()]
        lines += ["", "## Interpretation", "", "Insufficient evidence is kept separate from a genuine weakness. No strategy, risk, paper, live, credential, deployment, or execution state is changed.", ""]
        if report.get("event_coverage", {}).get("unavailable_in_source"):
            lines += ["Unavailable in source: " + ", ".join(report["event_coverage"]["unavailable_in_source"]) + ".", ""]
        if proposal is not None:
            lines += ["## Proposal", "", "Approval status: `PENDING_HUMAN`", "", "```json", json.dumps(proposal, indent=2, sort_keys=True), "```", ""]
        markdown_content = "\n".join(lines)

        def atomic_write(path: Path, content: str) -> None:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=path.parent,
                prefix=f".{path.name}.", suffix=".tmp", delete=False,
            ) as temporary:
                temporary.write(content)
                temporary_path = Path(temporary.name)
            temporary_path.replace(path)

        atomic_write(json_path, json_content)
        atomic_write(md_path, markdown_content)
        if self.config.keep_report_history:
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            atomic_write(directory / f"edge-refiner-{stamp}.json", json_content)
            atomic_write(directory / f"edge-refiner-{stamp}.md", markdown_content)
        return json_path, md_path

