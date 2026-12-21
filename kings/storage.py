
import json
import math
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .config import settings
from .models import utc_now
from .trade_rules import validate_trade


ALLOWED_EVENTS = {
    "PARTIAL_EXIT_CONFIRMED",
    "STOP_CONFIRMED",
    "STRUCTURAL_SL_CONFIRMED",
    "BREAKEVEN_STOP_CONFIRMED",
    "TP1_CONFIRMED",
    "TP2_CONFIRMED",
    "TP3_CONFIRMED",
    "TP1_PARTIAL_CONFIRMED",
    "TP2_PARTIAL_CONFIRMED",
    "TP3_PARTIAL_CONFIRMED",
    "FULL_TP_CONFIRMED",
    "CLOSED",
    "STOP_REVISED",
    "BREAKEVEN_PROTECTION_SET",
}

STOP_UPDATE_EVENTS = {"STOP_REVISED", "BREAKEVEN_PROTECTION_SET"}

ACTIVE_LIFECYCLES = {"ACTIVE", "WATCHING"}
TERMINAL_LIFECYCLES = {"INVALIDATED", "EXPIRED"}
ALL_LIFECYCLES = {
    "ACTIVE",
    "WATCHING",
    "INVALIDATED",
    "EXPIRED",
    "SUPERSEDED",
}

# Same structural POI tolerance: 0.10% of the price level.
POI_MATCH_FRACTION = Decimal("0.001")

# A geometry change exceeding 0.25% of its price scale is material.
MATERIAL_CHANGE_FRACTION = Decimal("0.0025")

MIN_PRICE_TOLERANCE = Decimal("0.00000001")

SIGNAL_GEOMETRY_FIELDS = (
    "entry_low",
    "entry_high",
    "stop",
    "structural_invalidation",
)


def _decimal(value):
    """Convert a value to a finite Decimal safely."""
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None

    return result if result.is_finite() else None


def _derive_setup_level(payload):
    """
    Recover the structural POI anchor.

    Existing strategy zone geometry:
    DEMAND:    support = entry_low + 0.60 * zone_width
    SUPPLY:    resistance = entry_low + 0.40 * zone_width
    BREAKOUT:  pivot = entry_low + (4/9) * zone_width
    BREAKDOWN: pivot = entry_low + (5/9) * zone_width
    """
    existing = _decimal(payload.get("setup_level"))

    if existing is not None and existing > 0:
        return existing

    low = _decimal(payload.get("entry_low"))
    high = _decimal(payload.get("entry_high"))

    if low is None or high is None or high < low:
        return None

    width = high - low
    method = str(payload.get("method", ""))

    if method == "4H_DEMAND_FIRST_TOUCH":
        level = low + width * Decimal("0.60")
    elif method == "4H_SUPPLY_FIRST_TOUCH":
        level = low + width * Decimal("0.40")
    elif method == "4H_BREAKOUT_RETEST":
        level = low + width * Decimal(4) / Decimal(9)
    elif method == "4H_BREAKDOWN_RETEST":
        level = low + width * Decimal(5) / Decimal(9)
    else:
        level = (low + high) / Decimal(2)

    return level if level > 0 else None


def _poi_tolerance(left, right):
    scale = max(
        abs(left),
        abs(right),
        MIN_PRICE_TOLERANCE,
    )
    return max(
        scale * POI_MATCH_FRACTION,
        MIN_PRICE_TOLERANCE,
    )


def _same_poi(left, right):
    if left is None or right is None:
        return False

    return abs(left - right) <= _poi_tolerance(left, right)


def _opportunity_key(symbol, side, method, setup_level):
    anchor = setup_level.quantize(Decimal("0.00000001"))
    return (
        f"{symbol}:{side}:{method}:POI:"
        f"{format(anchor, 'f')}"
    )


def _materially_changed(old_payload, new_payload):
    """Compare the setup's risk geometry using a 0.25% threshold."""
    for field in SIGNAL_GEOMETRY_FIELDS:
        old_value = _decimal(old_payload.get(field))
        new_value = _decimal(new_payload.get(field))

        if old_value is None or new_value is None:
            if old_value != new_value:
                return True
            continue

        scale = max(
            abs(old_value),
            abs(new_value),
            MIN_PRICE_TOLERANCE,
        )

        if abs(new_value - old_value) > (
            scale * MATERIAL_CHANGE_FRACTION
        ):
            return True

    old_targets = old_payload.get("targets") or []
    new_targets = new_payload.get("targets") or []

    if len(old_targets) != len(new_targets):
        return True

    for old_target, new_target in zip(old_targets, new_targets):
        old_value = _decimal(old_target)
        new_value = _decimal(new_target)

        if old_value is None or new_value is None:
            if old_value != new_value:
                return True
            continue

        scale = max(
            abs(old_value),
            abs(new_value),
            MIN_PRICE_TOLERANCE,
        )

        if abs(new_value - old_value) > (
            scale * MATERIAL_CHANGE_FRACTION
        ):
            return True

    return False


def _parse_datetime(value):
    if not value:
        return None

    try:
        parsed = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None

    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)

    return parsed


class Store:
    def __init__(self, db_path=None):
        path = Path(db_path or settings.kings_db_path)
        path.parent.mkdir(parents=True, exist_ok=True)

        self.lock = threading.RLock()
        self.db = sqlite3.connect(
            str(path),
            check_same_thread=False,
            timeout=30,
        )
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA busy_timeout = 30000")
        self.db.execute("PRAGMA foreign_keys = ON")

        self._init()

    def _init(self):
        with self.lock:
            self.db.executescript("""
            CREATE TABLE IF NOT EXISTS signals(
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              signal_key TEXT UNIQUE,
              symbol TEXT,
              side TEXT,
              method TEXT,
              status TEXT,
              payload TEXT,
              created_at TEXT,
              last_alert TEXT
            );

            CREATE TABLE IF NOT EXISTS trades(
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              symbol TEXT,
              side TEXT,
              entry_price REAL,
              quantity REAL,
              stop_price REAL,
              targets TEXT,
              best_favourable REAL,
              status TEXT,
              source_signal_id INTEGER,
              notes TEXT,
              created_at TEXT,
              updated_at TEXT
            );

            CREATE TABLE IF NOT EXISTS trade_events(
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              trade_id INTEGER,
              event_type TEXT,
              price REAL,
              quantity REAL,
              notes TEXT,
              created_at TEXT
            );

            CREATE TABLE IF NOT EXISTS scan_runs(
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              started_at TEXT,
              finished_at TEXT,
              status TEXT,
              summary TEXT
            );

            CREATE TABLE IF NOT EXISTS market_touch_events(
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              owner_type TEXT NOT NULL,
              owner_id INTEGER NOT NULL,
              generation INTEGER NOT NULL DEFAULT 1,
              event_type TEXT NOT NULL,
              price REAL NOT NULL,
              created_at TEXT NOT NULL,
              UNIQUE(owner_type, owner_id, generation, event_type)
            );

            CREATE TABLE IF NOT EXISTS signal_events(
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              signal_id INTEGER NOT NULL,
              opportunity_key TEXT,
              generation INTEGER NOT NULL,
              revision INTEGER NOT NULL,
              event_type TEXT NOT NULL,
              source_candle_close INTEGER,
              created_at TEXT NOT NULL,
              snapshot_json TEXT NOT NULL,
              notes TEXT
            );

            CREATE TABLE IF NOT EXISTS notification_deliveries(
              dedupe_key TEXT PRIMARY KEY,
              status TEXT NOT NULL,
              created_at TEXT NOT NULL,
              sent_at TEXT
            );

            CREATE TABLE IF NOT EXISTS telegram_message_retention(
              chat_id TEXT NOT NULL,
              message_id INTEGER NOT NULL,
              category TEXT NOT NULL,
              retention_group TEXT,
              sent_at TEXT NOT NULL,
              delete_at TEXT NOT NULL,
              status TEXT NOT NULL DEFAULT 'PENDING',
              attempts INTEGER NOT NULL DEFAULT 0,
              last_attempt_at TEXT,
              PRIMARY KEY(chat_id, message_id)
            );

            CREATE INDEX IF NOT EXISTS idx_telegram_retention_due
              ON telegram_message_retention(status, delete_at, last_attempt_at);

            CREATE TABLE IF NOT EXISTS telegram_updates(
              update_id INTEGER PRIMARY KEY,
              processed_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS opportunity_outcome_archive(
              month TEXT NOT NULL,
              symbol TEXT NOT NULL,
              side TEXT NOT NULL,
              method TEXT NOT NULL,
              engine TEXT NOT NULL,
              lifecycle_status TEXT NOT NULL,
              opportunity_count INTEGER NOT NULL DEFAULT 0,
              entry_touch_count INTEGER NOT NULL DEFAULT 0,
              archived_at TEXT NOT NULL,
              PRIMARY KEY(month,symbol,side,method,engine,lifecycle_status)
            );
            """)

            self._ensure_columns(
                "trades",
                {
                    "remaining_quantity": "REAL",
                    "realized_pnl": "REAL NOT NULL DEFAULT 0",
                    "outcome": "TEXT",
                    "engine": "TEXT",
                    "source_signal_method": "TEXT",
                    "source_signal_snapshot": "TEXT",
                    "initial_stop_price": "REAL",
                    "closed_at": "TEXT",
                    "idempotency_key": "TEXT",
                },
            )

            self._ensure_columns(
                "trade_events",
                {"idempotency_key": "TEXT"},
            )
            self.db.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_trades_idempotency_key "
                "ON trades(idempotency_key) WHERE idempotency_key IS NOT NULL"
            )
            self.db.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_trade_events_idempotency_key "
                "ON trade_events(trade_id, idempotency_key) "
                "WHERE idempotency_key IS NOT NULL"
            )

            self.db.execute("""
                UPDATE trades
                SET remaining_quantity = quantity
                WHERE status = 'OPEN'
                  AND remaining_quantity IS NULL
            """)
            self.db.execute("""
                UPDATE trades SET initial_stop_price=stop_price
                WHERE initial_stop_price IS NULL
            """)

            self._ensure_columns(
                "signals",
                {
                    "setup_level": "REAL",
                    "lifecycle_status": (
                        "TEXT NOT NULL DEFAULT 'ACTIVE'"
                    ),
                    "revision": "INTEGER NOT NULL DEFAULT 1",
                    "generation": "INTEGER NOT NULL DEFAULT 1",
                    "first_seen_at": "TEXT",
                    "last_seen_at": "TEXT",
                    "last_source_candle_close": "INTEGER",
                    "updated_at": "TEXT",
                    "canonical_signal_id": "INTEGER",
                    "superseded_by": "INTEGER",
                },
            )

            # Commit schema changes before signal migration.
            self.db.commit()

            self._migrate_legacy_signals()

            self.db.execute("""
                CREATE INDEX IF NOT EXISTS idx_signals_opportunity
                ON signals(
                    symbol,
                    side,
                    method,
                    lifecycle_status
                )
            """)

            self.db.execute("""
                CREATE INDEX IF NOT EXISTS idx_signal_events_signal
                ON signal_events(
                    signal_id,
                    generation,
                    revision
                )
            """)

            self.db.commit()

    def _ensure_columns(self, table, definitions):
        columns = {
            row["name"]
            for row in self.db.execute(
                f"PRAGMA table_info({table})"
            ).fetchall()
        }

        for name, definition in definitions.items():
            if name not in columns:
                self.db.execute(
                    f"ALTER TABLE {table} ADD COLUMN {name} {definition}"
                )

    def _record_signal_event(
        self,
        signal_id,
        opportunity_key,
        generation,
        revision,
        event_type,
        source_candle_close,
        snapshot,
        notes="",
    ):
        self.db.execute("""
            INSERT INTO signal_events
            (
                signal_id,
                opportunity_key,
                generation,
                revision,
                event_type,
                source_candle_close,
                created_at,
                snapshot_json,
                notes
            )
            VALUES(?,?,?,?,?,?,?,?,?)
        """, (
            signal_id,
            opportunity_key,
            generation,
            revision,
            event_type,
            source_candle_close,
            utc_now(),
            json.dumps(snapshot),
            notes,
        ))

    def _record_migration_event_once(
        self,
        signal_id,
        opportunity_key,
        generation,
        revision,
        event_type,
        source_candle_close,
        snapshot,
        notes="",
    ):
        existing = self.db.execute("""
            SELECT 1
            FROM signal_events
            WHERE signal_id=?
              AND generation=?
              AND event_type=?
              AND notes=?
            LIMIT 1
        """, (
            signal_id,
            generation,
            event_type,
            notes,
        )).fetchone()

        if existing:
            return

        self._record_signal_event(
            signal_id,
            opportunity_key,
            generation,
            revision,
            event_type,
            source_candle_close,
            snapshot,
            notes,
        )

    def _unique_opportunity_key(
        self,
        symbol,
        side,
        method,
        setup_level,
        signal_id=None,
    ):
        base = _opportunity_key(
            symbol,
            side,
            method,
            setup_level,
        )

        row = self.db.execute(
            "SELECT id FROM signals WHERE signal_key=?",
            (base,),
        ).fetchone()

        if row is None or row["id"] == signal_id:
            return base

        suffix = 1

        while True:
            candidate_key = f"{base}:ALT:{suffix}"

            row = self.db.execute(
                "SELECT id FROM signals WHERE signal_key=?",
                (candidate_key,),
            ).fetchone()

            if row is None or row["id"] == signal_id:
                return candidate_key

            suffix += 1

    def _migrate_legacy_signals(self):
        """
        Idempotently enrich legacy signal records and consolidate duplicates.

        The oldest record is kept canonical to preserve historical
        trade.source_signal_id references. Duplicate records are retained
        and marked SUPERSEDED; their original payloads are preserved
        in the signal event history.

        Existing lifecycle statuses are preserved across restarts.
        Rows are only written when migration actually changes their data;
        a no-op Store initialization must not refresh updated_at.
        """
        self.db.execute("BEGIN IMMEDIATE")

        try:
            rows = self.db.execute(
                "SELECT * FROM signals ORDER BY id ASC"
            ).fetchall()

            items = []

            for row in rows:
                record = dict(row)

                lifecycle = (
                    record.get("lifecycle_status") or "ACTIVE"
                )

                if lifecycle == "SUPERSEDED":
                    continue

                try:
                    payload = json.loads(
                        record.get("payload") or "{}"
                    )
                except (TypeError, json.JSONDecodeError):
                    payload = {}

                anchor = _derive_setup_level(payload)

                if anchor is not None:
                    payload["setup_level"] = round(
                        float(anchor), 8
                    )

                source_close = payload.get(
                    "source_candle_close"
                )

                try:
                    source_close = int(source_close)
                except (TypeError, ValueError):
                    source_close = record.get(
                        "last_source_candle_close"
                    )

                created_at = (
                    record.get("created_at")
                    or payload.get("created_at")
                    or utc_now()
                )

                first_seen = (
                    record.get("first_seen_at")
                    or created_at
                )

                last_seen = (
                    record.get("last_seen_at")
                    or created_at
                )

                items.append({
                    "row": record,
                    "payload": payload,
                    "anchor": anchor,
                    "source_close": source_close,
                    "created_at": created_at,
                    "first_seen": first_seen,
                    "last_seen": last_seen,
                })

            groups = []

            for item in items:
                row = item["row"]
                matched = None

                if item["anchor"] is not None:
                    for group in groups:
                        first = group[0]
                        first_row = first["row"]

                        same_family = (
                            first_row["symbol"] == row["symbol"]
                            and first_row["side"] == row["side"]
                            and first_row["method"] == row["method"]
                        )

                        if (
                            same_family
                            and _same_poi(
                                first["anchor"],
                                item["anchor"],
                            )
                        ):
                            matched = group
                            break

                if matched is None:
                    groups.append([item])
                else:
                    matched.append(item)

            for group in groups:
                group.sort(
                    key=lambda item: item["row"]["id"]
                )

                canonical = group[0]
                canonical_row = canonical["row"]
                canonical_id = canonical_row["id"]

                latest = max(
                    group,
                    key=lambda item: (
                        item["source_close"]
                        if item["source_close"] is not None
                        else -1,
                        item["row"]["id"],
                    ),
                )

                first_dates = [
                    item["first_seen"]
                    for item in group
                    if item["first_seen"]
                ]

                last_dates = [
                    item["last_seen"]
                    for item in group
                    if item["last_seen"]
                ]

                # Compare actual instants rather than timestamp strings.
                parsed_first_dates = [
                    (parsed, value)
                    for value in first_dates
                    if (parsed := _parse_datetime(value)) is not None
                ]

                parsed_last_dates = [
                    (parsed, value)
                    for value in last_dates
                    if (parsed := _parse_datetime(value)) is not None
                ]

                first_seen = (
                    min(parsed_first_dates, key=lambda item: item[0])[1]
                    if parsed_first_dates
                    else min(first_dates) if first_dates else utc_now()
                )

                last_seen = (
                    max(parsed_last_dates, key=lambda item: item[0])[1]
                    if parsed_last_dates
                    else max(last_dates) if last_dates else utc_now()
                )

                anchor = canonical["anchor"]
                old_key = canonical_row.get("signal_key")

                if anchor is not None:
                    key = self._unique_opportunity_key(
                        canonical_row["symbol"],
                        canonical_row["side"],
                        canonical_row["method"],
                        anchor,
                        signal_id=canonical_id,
                    )
                else:
                    key = old_key

                generation = canonical_row.get("generation") or 1
                revision = canonical_row.get("revision") or 1

                # Preserve an existing lifecycle status.
                lifecycle = (
                    canonical_row.get("lifecycle_status")
                    or "ACTIVE"
                )

                if lifecycle not in ALL_LIFECYCLES:
                    lifecycle = "ACTIVE"

                self._record_migration_event_once(
                    canonical_id,
                    key,
                    generation,
                    revision,
                    "CREATED",
                    canonical["source_close"],
                    canonical["payload"],
                    "Legacy canonical signal preserved during migration.",
                )

                for duplicate in group[1:]:
                    duplicate_row = duplicate["row"]
                    duplicate_id = duplicate_row["id"]

                    self._record_migration_event_once(
                        canonical_id,
                        key,
                        generation,
                        revision,
                        "LEGACY_MERGED",
                        duplicate["source_close"],
                        duplicate["payload"],
                        (
                            f"Legacy signal #{duplicate_id} merged into "
                            f"canonical signal #{canonical_id}."
                        ),
                    )

                    # Do not rewrite already-consolidated duplicate rows.
                    if (
                        duplicate_row.get("lifecycle_status") != "SUPERSEDED"
                        or duplicate_row.get("canonical_signal_id") != canonical_id
                        or duplicate_row.get("superseded_by") != canonical_id
                    ):
                        self.db.execute("""
                            UPDATE signals
                            SET lifecycle_status='SUPERSEDED',
                                canonical_signal_id=?,
                                superseded_by=?,
                                updated_at=?
                            WHERE id=?
                        """, (
                            canonical_id,
                            canonical_id,
                            utc_now(),
                            duplicate_id,
                        ))

                latest_payload = dict(latest["payload"])

                if anchor is not None:
                    latest_payload["setup_level"] = round(
                        float(anchor), 8
                    )

                desired_status = latest_payload.get(
                    "status",
                    canonical_row.get("status"),
                )
                desired_payload = json.dumps(latest_payload)
                desired_setup_level = (
                    float(anchor) if anchor is not None else None
                )
                desired_values = {
                    "signal_key": key,
                    "status": desired_status,
                    "payload": desired_payload,
                    "setup_level": desired_setup_level,
                    "lifecycle_status": lifecycle,
                    "revision": revision,
                    "generation": generation,
                    "first_seen_at": first_seen,
                    "last_seen_at": last_seen,
                    "last_source_candle_close": latest["source_close"],
                    "canonical_signal_id": canonical_id,
                    "superseded_by": None,
                }

                # Compare the payload semantically so harmless JSON
                # formatting differences do not cause writes on restart.
                try:
                    existing_payload = json.loads(
                        canonical_row.get("payload") or "{}"
                    )
                except (TypeError, json.JSONDecodeError):
                    existing_payload = None

                # SQLite REAL values can round-trip with tiny binary
                # floating-point differences. setup_level is defined at
                # 8 decimal places, so compare at that precision to avoid
                # false migration writes and updated_at refreshes.
                changed_columns = []
                for column, value in desired_values.items():
                    if column == "payload":
                        continue

                    existing_value = canonical_row.get(column)

                    if column == "setup_level":
                        existing_decimal = _decimal(existing_value)
                        desired_decimal = _decimal(value)
                        same_value = (
                            existing_decimal is None
                            and desired_decimal is None
                        ) or (
                            existing_decimal is not None
                            and desired_decimal is not None
                            and existing_decimal.quantize(
                                Decimal("0.00000001")
                            ) == desired_decimal.quantize(
                                Decimal("0.00000001")
                            )
                        )
                    else:
                        same_value = existing_value == value

                    if not same_value:
                        changed_columns.append(column)

                changed = (
                    existing_payload != latest_payload
                    or bool(changed_columns)
                )

                if changed:
                    self.db.execute("""
                        UPDATE signals
                        SET signal_key=?,
                            status=?,
                            payload=?,
                            setup_level=?,
                            lifecycle_status=?,
                            revision=?,
                            generation=?,
                            first_seen_at=?,
                            last_seen_at=?,
                            last_source_candle_close=?,
                            updated_at=?,
                            canonical_signal_id=?,
                            superseded_by=NULL
                        WHERE id=?
                    """, (
                        key,
                        desired_status,
                        desired_payload,
                        desired_setup_level,
                        lifecycle,
                        revision,
                        generation,
                        first_seen,
                        last_seen,
                        latest["source_close"],
                        utc_now(),
                        canonical_id,
                        canonical_id,
                    ))

        except Exception:
            self.db.rollback()
            raise
        else:
            self.db.commit()

    def _find_matching_signal(self, payload, setup_level):
        rows = self.db.execute("""
            SELECT *
            FROM signals
            WHERE symbol=?
              AND side=?
              AND method=?
              AND lifecycle_status != 'SUPERSEDED'
            ORDER BY id DESC
        """, (
            payload["symbol"],
            payload["side"],
            payload["method"],
        )).fetchall()

        matches = []

        for row in rows:
            stored_level = _decimal(row["setup_level"])

            if stored_level is None:
                try:
                    old_payload = json.loads(
                        row["payload"] or "{}"
                    )
                except (TypeError, json.JSONDecodeError):
                    continue

                stored_level = _derive_setup_level(old_payload)

            if _same_poi(stored_level, setup_level):
                matches.append((
                    row,
                    abs(stored_level - setup_level),
                ))

        if not matches:
            return None

        matches.sort(
            key=lambda item: (
                item[0]["lifecycle_status"] not in ACTIVE_LIFECYCLES,
                item[1],
                -item[0]["id"],
            )
        )

        return matches[0][0]

    def add_signal(self, candidate):
        """
        Upsert a technical candidate into its structural opportunity.

        Returns a structured outcome:
        CREATED, REFRESHED, MATERIALLY_UPDATED, REOPENED,
        UNCHANGED or TERMINAL.
        """
        payload = (
            candidate.to_dict()
            if hasattr(candidate, "to_dict")
            else dict(candidate)
        )

        required = ("symbol", "side", "method")

        if any(not payload.get(field) for field in required):
            raise ValueError(
                "Signal is missing identity fields."
            )

        setup_level = _derive_setup_level(payload)

        if setup_level is None:
            raise ValueError(
                "Signal has no recoverable POI setup level."
            )

        payload["setup_level"] = round(
            float(setup_level), 8
        )

        now = utc_now()
        source_close = payload.get("source_candle_close")

        try:
            source_close = int(source_close)
        except (TypeError, ValueError):
            source_close = None

        with self.lock:
            self.db.execute("BEGIN IMMEDIATE")

            try:
                existing = self._find_matching_signal(
                    payload,
                    setup_level,
                )

                if existing is None:
                    key = self._unique_opportunity_key(
                        payload["symbol"],
                        payload["side"],
                        payload["method"],
                        setup_level,
                    )

                    created_at = payload.get("created_at") or now

                    cur = self.db.execute("""
                        INSERT INTO signals
                        (
                            signal_key,
                            symbol,
                            side,
                            method,
                            status,
                            payload,
                            created_at,
                            setup_level,
                            lifecycle_status,
                            revision,
                            generation,
                            first_seen_at,
                            last_seen_at,
                            last_source_candle_close,
                            updated_at
                        )
                        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """, (
                        key,
                        payload["symbol"],
                        payload["side"],
                        payload["method"],
                        payload.get(
                            "status",
                            "ACTIONABLE_SIGNAL",
                        ),
                        json.dumps(payload),
                        created_at,
                        float(setup_level),
                        "ACTIVE",
                        1,
                        1,
                        now,
                        now,
                        source_close,
                        now,
                    ))

                    signal_id = cur.lastrowid

                    self.db.execute("""
                        UPDATE signals
                        SET canonical_signal_id=?
                        WHERE id=?
                    """, (signal_id, signal_id))

                    self._record_signal_event(
                        signal_id,
                        key,
                        1,
                        1,
                        "CREATED",
                        source_close,
                        payload,
                        "New structural opportunity created.",
                    )

                    self.db.commit()

                    return {
                        "action": "CREATED",
                        "signal_id": signal_id,
                        "opportunity_key": key,
                        "revision": 1,
                        "generation": 1,
                        "lifecycle_status": "ACTIVE",
                        "should_alert": True,
                        "payload": payload,
                    }

                signal_id = existing["id"]
                key = existing["signal_key"]

                old_generation = existing["generation"] or 1
                old_revision = existing["revision"] or 1
                old_lifecycle = (
                    existing["lifecycle_status"] or "ACTIVE"
                )

                try:
                    old_payload = json.loads(
                        existing["payload"] or "{}"
                    )
                except (TypeError, json.JSONDecodeError):
                    old_payload = {}

                old_source_close = (
                    existing["last_source_candle_close"]
                )

                if old_source_close is None:
                    old_source_close = old_payload.get(
                        "source_candle_close"
                    )

                # Reject out-of-order scans before they can overwrite
                # newer opportunity geometry or lifecycle information.
                if (
                    source_close is not None
                    and old_source_close is not None
                    and source_close < int(old_source_close)
                ):
                    self.db.rollback()

                    return {
                        "action": "STALE",
                        "signal_id": signal_id,
                        "opportunity_key": key,
                        "revision": old_revision,
                        "generation": old_generation,
                        "lifecycle_status": old_lifecycle,
                        "should_alert": False,
                        "payload": old_payload,
                    }

                materially_changed = _materially_changed(
                    old_payload,
                    payload,
                )

                newer_completed_candle = (
                    source_close is not None
                    and (
                        old_source_close is None
                        or source_close > old_source_close
                    )
                )

                generation = old_generation
                revision = old_revision
                lifecycle = "ACTIVE"
                should_alert = False
                event_type = None
                action = "UNCHANGED"
                notes = ""

                # A terminal signal can only reopen on a newer
                # completed 4H candle.
                if old_lifecycle in TERMINAL_LIFECYCLES:
                    if not newer_completed_candle:
                        self.db.execute("""
                            UPDATE signals
                            SET last_seen_at=?,
                                updated_at=?
                            WHERE id=?
                        """, (
                            now,
                            now,
                            signal_id,
                        ))

                        self.db.commit()

                        return {
                            "action": "TERMINAL",
                            "signal_id": signal_id,
                            "opportunity_key": key,
                            "revision": old_revision,
                            "generation": old_generation,
                            "lifecycle_status": old_lifecycle,
                            "should_alert": False,
                            "payload": old_payload,
                        }

                    generation += 1
                    revision = 1
                    action = "REOPENED"
                    event_type = "REOPENED"
                    should_alert = True
                    notes = (
                        "A new completed 4H candle produced a qualifying "
                        "candidate for a previously terminal POI."
                    )

                elif materially_changed:
                    revision += 1
                    action = "MATERIALLY_UPDATED"
                    event_type = "MATERIALLY_UPDATED"
                    should_alert = True
                    notes = (
                        "Risk geometry changed beyond the configured "
                        "0.25% price-scale threshold."
                    )

                elif (
                    newer_completed_candle
                    or old_lifecycle == "WATCHING"
                ):
                    revision += 1
                    action = "REFRESHED"
                    event_type = "REFRESHED"
                    notes = (
                        "Same structural opportunity reassessed or "
                        "returned on a subsequent scan."
                    )

                # Keep the original opportunity creation time for lineage,
                # but give a newly reopened generation its own age window.
                payload["created_at"] = (
                    old_payload.get("created_at")
                    or existing["created_at"]
                    or payload.get("created_at")
                )
                first_seen_at = now if action == "REOPENED" else (
                    existing["first_seen_at"] or existing["created_at"] or now
                )

                self.db.execute("""
                    UPDATE signals
                    SET status=?,
                        payload=?,
                        lifecycle_status=?,
                        revision=?,
                        generation=?,
                        first_seen_at=?,
                        last_seen_at=?,
                        last_source_candle_close=?,
                        updated_at=?
                    WHERE id=?
                """, (
                    payload.get(
                        "status",
                        "ACTIONABLE_SIGNAL",
                    ),
                    json.dumps(payload),
                    lifecycle,
                    revision,
                    generation,
                    first_seen_at,
                    now,
                    (
                        source_close
                        if source_close is not None
                        else old_source_close
                    ),
                    now,
                    signal_id,
                ))

                if event_type:
                    self._record_signal_event(
                        signal_id,
                        key,
                        generation,
                        revision,
                        event_type,
                        source_close,
                        payload,
                        notes,
                    )

                self.db.commit()

                return {
                    "action": action,
                    "signal_id": signal_id,
                    "opportunity_key": key,
                    "revision": revision,
                    "generation": generation,
                    "lifecycle_status": lifecycle,
                    "should_alert": should_alert,
                    "payload": payload,
                }

            except Exception:
                self.db.rollback()
                raise

    def mark_missing_signals_watching(
        self,
        symbol,
        observed_signal_ids,
    ):
        """
        Move absent ACTIVE opportunities to WATCHING.

        Absence from one scan never means structural invalidation.
        """
        observed = {
            int(value)
            for value in observed_signal_ids
        }

        changed = 0

        with self.lock:
            self.db.execute("BEGIN IMMEDIATE")

            try:
                rows = self.db.execute("""
                    SELECT *
                    FROM signals
                    WHERE symbol=?
                      AND lifecycle_status='ACTIVE'
                """, (symbol,)).fetchall()

                for row in rows:
                    if row["id"] in observed:
                        continue

                    try:
                        snapshot = json.loads(
                            row["payload"] or "{}"
                        )
                    except (TypeError, json.JSONDecodeError):
                        snapshot = {}

                    self.db.execute("""
                        UPDATE signals
                        SET lifecycle_status='WATCHING',
                            updated_at=?
                        WHERE id=?
                    """, (
                        utc_now(),
                        row["id"],
                    ))

                    self._record_signal_event(
                        row["id"],
                        row["signal_key"],
                        row["generation"],
                        row["revision"],
                        "WATCHING",
                        row["last_source_candle_close"],
                        snapshot,
                        "Opportunity absent from the latest scan; "
                        "retained for monitoring.",
                    )

                    changed += 1

                self.db.commit()
                return changed

            except Exception:
                self.db.rollback()
                raise

    def update_signal_lifecycle(
        self,
        symbol,
        current_price,
        max_age_hours=None,
    ):
        """
        Check structural invalidation, consumed TP1 runway and age.

        Price observations never establish fills or trade closures.
        """
        price = _decimal(current_price)

        if price is None or price <= 0:
            raise ValueError(
                "Current price must be positive and finite."
            )

        now_dt = datetime.now(timezone.utc)
        now = now_dt.isoformat()

        changed = {
            "invalidated": 0,
            "expired": 0,
            "events": [],
        }

        with self.lock:
            self.db.execute("BEGIN IMMEDIATE")

            try:
                rows = self.db.execute("""
                    SELECT *
                    FROM signals
                    WHERE symbol=?
                      AND lifecycle_status IN ('ACTIVE','WATCHING')
                """, (symbol,)).fetchall()

                for row in rows:
                    try:
                        payload = json.loads(
                            row["payload"] or "{}"
                        )
                    except (TypeError, json.JSONDecodeError):
                        payload = {}

                    side = row["side"]

                    invalidation = _decimal(
                        payload.get("structural_invalidation")
                    )

                    targets = payload.get("targets") or []
                    tp1 = (
                        _decimal(targets[0])
                        if targets
                        else None
                    )

                    new_status = None
                    event_type = None
                    notes = ""

                    if invalidation is not None:
                        crossed = (
                            price <= invalidation
                            if side == "LONG"
                            else price >= invalidation
                        )

                        if crossed:
                            new_status = "INVALIDATED"
                            event_type = "INVALIDATED"
                            notes = (
                                "Observed price crossed structural "
                                "invalidation. No execution inferred."
                            )

                    if new_status is None and tp1 is not None:
                        target_consumed = (
                            price >= tp1
                            if side == "LONG"
                            else price <= tp1
                        )

                        if target_consumed:
                            new_status = "EXPIRED"
                            event_type = "EXPIRED"
                            notes = (
                                "TP1 runway consumed; original entry "
                                "opportunity is no longer actionable."
                            )

                    if (
                        new_status is None
                        and max_age_hours is not None
                    ):
                        try:
                            age_limit = float(max_age_hours)
                        except (TypeError, ValueError):
                            age_limit = None

                        first_seen = _parse_datetime(
                            row["first_seen_at"]
                            or row["created_at"]
                        )

                        if (
                            age_limit is not None
                            and age_limit > 0
                            and first_seen is not None
                        ):
                            age_hours = (
                                now_dt - first_seen
                            ).total_seconds() / 3600

                            if age_hours >= age_limit:
                                new_status = "EXPIRED"
                                event_type = "EXPIRED"
                                notes = (
                                    "Configured maximum signal age "
                                    "has been exceeded."
                                )

                    if new_status is None:
                        continue

                    self.db.execute("""
                        UPDATE signals
                        SET lifecycle_status=?,
                            updated_at=?
                        WHERE id=?
                    """, (
                        new_status,
                        now,
                        row["id"],
                    ))

                    self._record_signal_event(
                        row["id"],
                        row["signal_key"],
                        row["generation"],
                        row["revision"],
                        event_type,
                        row["last_source_candle_close"],
                        payload,
                        notes,
                    )

                    if new_status == "INVALIDATED":
                        changed["invalidated"] += 1
                    else:
                        changed["expired"] += 1
                    changed["events"].append({
                        "signal_id": int(row["id"]),
                        "symbol": row["symbol"],
                        "side": row["side"],
                        "method": row["method"],
                        "generation": int(row["generation"] or 1),
                        "revision": int(row["revision"] or 1),
                        "event_type": event_type,
                        "lifecycle_status": new_status,
                        "price": float(price),
                        "notes": notes,
                    })

                self.db.commit()
                return changed

            except Exception:
                self.db.rollback()
                raise


    def record_market_touch(self, owner_type, owner_id, generation, event_type, price):
        """Persist one observed price-touch notification per lifecycle event."""
        if owner_type not in {"SIGNAL", "TRADE"}:
            raise ValueError("Unsupported market-touch owner type.")
        if not isinstance(event_type, str) or not event_type:
            raise ValueError("Market-touch event type is required.")
        value = _decimal(price)
        if value is None or value <= 0:
            raise ValueError("Market-touch price must be positive and finite.")
        with self.lock:
            cursor = self.db.execute(
                "INSERT OR IGNORE INTO market_touch_events "
                "(owner_type,owner_id,generation,event_type,price,created_at) "
                "VALUES(?,?,?,?,?,?)",
                (owner_type, int(owner_id), int(generation or 1), event_type,
                 float(value), utc_now()),
            )
            self.db.commit()
            return cursor.rowcount == 1

    def has_market_touch(self, owner_type, owner_id, generation, event_type):
        with self.lock:
            return self.db.execute(
                "SELECT 1 FROM market_touch_events WHERE owner_type=? "
                "AND owner_id=? AND generation=? AND event_type=?",
                (owner_type, int(owner_id), int(generation or 1), event_type),
            ).fetchone() is not None

    def claim_notification(self, dedupe_key, stale_after_seconds=300):
        """Claim a notification unless it was already delivered recently."""
        if not isinstance(dedupe_key, str) or not dedupe_key:
            raise ValueError("Notification dedupe key is required.")
        with self.lock:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                row = self.db.execute(
                    "SELECT status, created_at FROM notification_deliveries "
                    "WHERE dedupe_key=?", (dedupe_key,)
                ).fetchone()
                if row and row["status"] == "SENT":
                    self.db.commit()
                    return False
                if row and row["status"] == "PENDING":
                    created = _parse_datetime(row["created_at"])
                    if created and (datetime.now(timezone.utc) - created).total_seconds() < stale_after_seconds:
                        self.db.commit()
                        return False
                now = utc_now()
                self.db.execute(
                    "INSERT INTO notification_deliveries "
                    "(dedupe_key,status,created_at,sent_at) VALUES(?, 'PENDING', ?, NULL) "
                    "ON CONFLICT(dedupe_key) DO UPDATE SET "
                    "status='PENDING', created_at=excluded.created_at, sent_at=NULL",
                    (dedupe_key, now),
                )
                self.db.commit()
                return True
            except Exception:
                self.db.rollback()
                raise

    def complete_notification(self, dedupe_key, delivered):
        with self.lock:
            self.db.execute(
                "UPDATE notification_deliveries SET status=?, sent_at=? "
                "WHERE dedupe_key=?",
                ("SENT" if delivered else "FAILED", utc_now() if delivered else None, dedupe_key),
            )
            self.db.commit()

    def record_telegram_message_for_retention(
        self, chat_id, message_id, category, *, retention_group=None,
        sent_at=None, ttl_seconds=24 * 60 * 60,
        previous_review_delete_after_seconds=5 * 60,
    ):
        """Track one bot message for bounded Telegram deletion, never trade data."""
        allowed = {
            "HOURLY_OPPORTUNITY_REVIEW", "OPPORTUNITY_EXPIRED",
            "ENTRY_ZONE_TOUCHED", "ENTRY_APPROACHING",
        }
        if category not in allowed:
            raise ValueError("Unsupported Telegram retention category.")
        if not str(chat_id) or isinstance(message_id, bool) or int(message_id) <= 0:
            raise ValueError("Valid Telegram chat and message identifiers are required.")
        sent = _parse_datetime(sent_at) if sent_at else datetime.now(timezone.utc)
        if sent is None:
            raise ValueError("Telegram message sent time is invalid.")
        sent = sent.astimezone(timezone.utc)
        now = datetime.now(timezone.utc)
        delete_at = sent + timedelta(seconds=int(ttl_seconds))
        with self.lock:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                if category == "HOURLY_OPPORTUNITY_REVIEW":
                    superseded_delete_at = now + timedelta(
                        seconds=int(previous_review_delete_after_seconds)
                    )
                    self.db.execute(
                        "UPDATE telegram_message_retention SET delete_at=? "
                        "WHERE chat_id=? AND category='HOURLY_OPPORTUNITY_REVIEW' "
                        "AND status='PENDING' AND COALESCE(retention_group,'')<>? "
                        "AND delete_at>?",
                        (superseded_delete_at.isoformat(), str(chat_id),
                         str(retention_group or ""), superseded_delete_at.isoformat()),
                    )
                self.db.execute(
                    "INSERT OR IGNORE INTO telegram_message_retention "
                    "(chat_id,message_id,category,retention_group,sent_at,delete_at,status) "
                    "VALUES(?,?,?,?,?,?,'PENDING')",
                    (str(chat_id), int(message_id), category,
                     str(retention_group) if retention_group is not None else None,
                     sent.isoformat(), delete_at.isoformat()),
                )
                self.db.commit()
            except Exception:
                self.db.rollback()
                raise

    def due_telegram_message_deletions(self, *, now=None, limit=50):
        now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        retry_before = now - timedelta(seconds=30)
        with self.lock:
            rows = self.db.execute(
                "SELECT chat_id,message_id,sent_at,category,attempts "
                "FROM telegram_message_retention WHERE status='PENDING' "
                "AND delete_at<=? AND (last_attempt_at IS NULL OR last_attempt_at<=?) "
                "ORDER BY delete_at LIMIT ?",
                (now.isoformat(), retry_before.isoformat(), max(1, min(int(limit), 200))),
            ).fetchall()
            return [dict(row) for row in rows]

    def complete_telegram_message_deletion(
        self, chat_id, message_id, deleted, *, attempted_at=None,
    ):
        attempted_at = (attempted_at or datetime.now(timezone.utc)).astimezone(timezone.utc)
        with self.lock:
            if deleted:
                self.db.execute(
                    "DELETE FROM telegram_message_retention WHERE chat_id=? AND message_id=?",
                    (str(chat_id), int(message_id)),
                )
            else:
                row = self.db.execute(
                    "SELECT sent_at FROM telegram_message_retention WHERE chat_id=? AND message_id=?",
                    (str(chat_id), int(message_id)),
                ).fetchone()
                sent = _parse_datetime(row["sent_at"]) if row else None
                status = "FAILED" if sent and (attempted_at - sent).total_seconds() >= 47 * 3600 else "PENDING"
                self.db.execute(
                    "UPDATE telegram_message_retention SET attempts=attempts+1, "
                    "last_attempt_at=?,status=? WHERE chat_id=? AND message_id=?",
                    (attempted_at.isoformat(), status, str(chat_id), int(message_id)),
                )
            self.db.execute(
                "DELETE FROM telegram_message_retention WHERE status='FAILED' "
                "AND sent_at<?",
                ((attempted_at - timedelta(days=7)).isoformat(),),
            )
            self.db.commit()

    def claim_telegram_update(self, update_id):
        """Persist inbound update deduplication before processing callbacks."""
        with self.lock:
            cursor = self.db.execute(
                "INSERT OR IGNORE INTO telegram_updates (update_id,processed_at) "
                "VALUES(?,?)", (int(update_id), utc_now())
            )
            self.db.execute(
                "DELETE FROM telegram_updates WHERE update_id NOT IN "
                "(SELECT update_id FROM telegram_updates ORDER BY update_id DESC LIMIT 1000)"
            )
            self.db.commit()
            return cursor.rowcount == 1

    def telegram_update_processed(self, update_id):
        with self.lock:
            return self.db.execute(
                "SELECT 1 FROM telegram_updates WHERE update_id=?",
                (int(update_id),),
            ).fetchone() is not None

    def recent_signals(self, limit=50):
        """Return canonical opportunities, excluding merged duplicates."""
        with self.lock:
            rows = self.db.execute("""
                SELECT *
                FROM signals
                WHERE lifecycle_status != 'SUPERSEDED'
                ORDER BY id DESC
                LIMIT ?
            """, (limit,)).fetchall()

            return [dict(row) for row in rows]

    def active_signals(self, symbols=None):
        """Return every canonical opportunity still under lifecycle monitoring."""
        query = (
            "SELECT * FROM signals "
            "WHERE lifecycle_status IN ('ACTIVE','WATCHING') "
            "AND lifecycle_status != 'SUPERSEDED'"
        )
        params = ()
        if symbols:
            symbols = tuple(sorted(set(symbols)))
            placeholders = ",".join("?" for _ in symbols)
            query += f" AND symbol IN ({placeholders})"
            params = symbols
        query += " ORDER BY symbol, id DESC"
        with self.lock:
            rows = self.db.execute(query, params).fetchall()
            return [dict(row) for row in rows]

    def get_signal(self, signal_id):
        with self.lock:
            row = self.db.execute(
                "SELECT * FROM signals WHERE id=?", (int(signal_id),)
            ).fetchone()
            return dict(row) if row else None

    def signal_history(self, signal_id):
        """Return revisions and merge history for a signal."""
        with self.lock:
            row = self.db.execute(
                "SELECT * FROM signals WHERE id=?",
                (signal_id,),
            ).fetchone()

            if not row:
                raise ValueError("Signal not found.")

            canonical_id = (
                row["canonical_signal_id"]
                or row["superseded_by"]
                or row["id"]
            )

            events = self.db.execute("""
                SELECT *
                FROM signal_events
                WHERE signal_id=?
                ORDER BY id ASC
            """, (canonical_id,)).fetchall()

            return [dict(event) for event in events]

    def recent_signal_events(self, limit=50):
        """Return recent lifecycle and revision events with signal context."""
        with self.lock:
            rows = self.db.execute("""
                SELECT e.*, s.symbol, s.side, s.method,
                       s.lifecycle_status AS current_lifecycle_status
                FROM signal_events AS e
                JOIN signals AS s ON s.id=e.signal_id
                WHERE s.lifecycle_status != 'SUPERSEDED'
                ORDER BY e.id DESC
                LIMIT ?
            """, (max(1, min(int(limit), 200)),)).fetchall()
            return [dict(row) for row in rows]

    @staticmethod
    def _validate_idempotency_key(idempotency_key):
        if idempotency_key is None:
            return None
        if (
            not isinstance(idempotency_key, str)
            or not idempotency_key.strip()
            or len(idempotency_key) > 200
        ):
            raise ValueError(
                "Idempotency key must be a non-empty string of 200 characters or fewer."
            )
        return idempotency_key

    def add_trade(self, data, *, idempotency_key=None):
        validate_trade(
            data["symbol"],
            data["side"],
            data["entry_price"],
            data.get("quantity"),
            data["stop_price"],
            data["targets"],
        )

        quantity = data.get("quantity")
        idempotency_key = self._validate_idempotency_key(idempotency_key)
        now = utc_now()
        engine = data.get("engine")
        source_signal_method = data.get("source_signal_method")
        source_signal_snapshot = data.get("source_signal_snapshot")
        if isinstance(source_signal_snapshot, dict):
            source_signal_snapshot = json.dumps(source_signal_snapshot)

        with self.lock:
            source_signal_id = data.get("source_signal_id")
            if source_signal_id is not None:
                try:
                    source_signal_id = int(source_signal_id)
                except (TypeError, ValueError) as exc:
                    raise ValueError("Source signal ID must be a positive integer.") from exc
                if source_signal_id <= 0:
                    raise ValueError("Source signal ID must be a positive integer.")
                source = self.db.execute(
                    "SELECT symbol,side,method,payload FROM signals WHERE id=?",
                    (source_signal_id,),
                ).fetchone()
                if source is None:
                    raise ValueError("Source signal was not found.")
                if source["symbol"] != data["symbol"] or source["side"] != data["side"]:
                    raise ValueError("Source signal symbol and side must match the confirmed trade.")
                source_signal_method = source_signal_method or source["method"]
                try:
                    source_payload = json.loads(source["payload"] or "{}")
                    engine = engine or source_payload.get("engine")
                    source_signal_snapshot = source_signal_snapshot or json.dumps(source_payload)
                except (TypeError, ValueError, AttributeError):
                    pass

            if idempotency_key is not None:
                existing = self.db.execute(
                    "SELECT id,symbol,side,entry_price,quantity,stop_price,targets,source_signal_id "
                    "FROM trades WHERE idempotency_key=?",
                    (idempotency_key,),
                ).fetchone()
                if existing is not None:
                    existing_targets = json.loads(existing["targets"] or "[]")
                    if (
                        existing["symbol"] != data["symbol"]
                        or existing["side"] != data["side"]
                        or float(existing["entry_price"]) != float(data["entry_price"])
                        or existing["quantity"] != quantity
                        or float(existing["stop_price"]) != float(data["stop_price"])
                        or existing_targets != data["targets"]
                        or existing["source_signal_id"] != source_signal_id
                    ):
                        raise ValueError("Idempotency key was already used for a different trade.")
                    return int(existing["id"])

            cur = self.db.execute("""
                INSERT INTO trades
                (
                    symbol,
                    side,
                    entry_price,
                    quantity,
                    remaining_quantity,
                    stop_price,
                    initial_stop_price,
                    targets,
                    status,
                    source_signal_id,
                    idempotency_key,
                    source_signal_method,
                    source_signal_snapshot,
                    notes,
                    engine,
                    created_at,
                    updated_at
                )
                VALUES(?,?,?,?,?,?,?,?,'OPEN',?,?,?,?,?,?,?,?)
            """, (
                data["symbol"],
                data["side"],
                data["entry_price"],
                quantity,
                quantity,
                data["stop_price"],
                data.get("initial_stop_price", data["stop_price"]),
                json.dumps(data["targets"]),
                source_signal_id,
                idempotency_key,
                source_signal_method,
                source_signal_snapshot,
                data.get("notes", ""),
                engine,
                now,
                now,
            ))

            trade_id = cur.lastrowid

            self.db.execute("""
                INSERT INTO trade_events
                (trade_id,event_type,notes,created_at)
                VALUES(?,?,?,?)
            """, (
                trade_id,
                "USER_CONFIRMED_FILL",
                data.get("notes", ""),
                now,
            ))

            self.db.commit()
            return trade_id

    def trades(self, open_only=False):
        query = (
            "SELECT * FROM trades"
            + (" WHERE status='OPEN'" if open_only else "")
            + " ORDER BY id DESC"
        )

        with self.lock:
            rows = self.db.execute(query).fetchall()
            return [dict(row) for row in rows]

    def event(
        self,
        trade_id,
        event_type,
        price=None,
        quantity=None,
        notes="",
        idempotency_key=None,
    ):
        if event_type not in ALLOWED_EVENTS:
            raise ValueError(
                "Unsupported trade event type."
            )

        idempotency_key = self._validate_idempotency_key(idempotency_key)

        if price is not None:
            if (
                not isinstance(price, (int, float))
                or not math.isfinite(price)
                or price <= 0
            ):
                raise ValueError(
                    "Event price must be a positive finite number."
                )

        if quantity is not None:
            if (
                not isinstance(quantity, (int, float))
                or not math.isfinite(quantity)
                or quantity <= 0
            ):
                raise ValueError(
                    "Event quantity must be a positive finite number."
                )

        if event_type in STOP_UPDATE_EVENTS and price is None:
            raise ValueError("A stop update requires the new stop price.")

        partial_event = event_type == "PARTIAL_EXIT_CONFIRMED" or event_type.endswith("_PARTIAL_CONFIRMED")
        if partial_event:
            if price is None or quantity is None:
                raise ValueError(
                    "A confirmed partial exit requires both "
                    "price and quantity."
                )

        if event_type in {
            "STOP_CONFIRMED",
            "STRUCTURAL_SL_CONFIRMED",
            "BREAKEVEN_STOP_CONFIRMED",
            "TP1_CONFIRMED",
            "TP2_CONFIRMED",
            "TP3_CONFIRMED",
            "FULL_TP_CONFIRMED",
            "CLOSED",
        } and price is None:
            raise ValueError("A confirmed closure requires the actual exit price.")

        with self.lock:
            try:
                self.db.execute("BEGIN IMMEDIATE")

                trade = self.db.execute(
                    "SELECT * FROM trades WHERE id=?",
                    (trade_id,),
                ).fetchone()

                if not trade:
                    raise ValueError("Trade not found.")

                if idempotency_key is not None:
                    existing = self.db.execute(
                        "SELECT id,event_type,price,quantity,notes FROM trade_events "
                        "WHERE trade_id=? AND idempotency_key=?",
                        (trade_id, idempotency_key),
                    ).fetchone()
                    if existing is not None:
                        if (
                            existing["event_type"] != event_type
                            or existing["price"] != price
                            or existing["quantity"] != quantity
                            or existing["notes"] != notes
                        ):
                            raise ValueError(
                                "Idempotency key was already used for a different event."
                            )
                        self.db.commit()
                        return int(existing["id"])

                if trade["status"] != "OPEN":
                    raise ValueError("Trade is already closed.")

                if event_type in STOP_UPDATE_EVENTS:
                    if event_type == "BREAKEVEN_PROTECTION_SET" and not math.isclose(
                        float(price), float(trade["entry_price"]), rel_tol=1e-8, abs_tol=1e-8
                    ):
                        raise ValueError("Breakeven protection must be set at the confirmed entry price.")
                    self.db.execute(
                        "UPDATE trades SET stop_price=?, updated_at=? WHERE id=?",
                        (float(price), utc_now(), trade_id),
                    )
                elif partial_event:
                    remaining = trade["remaining_quantity"]

                    if remaining is None:
                        raise ValueError(
                            "Cannot record a partial exit because "
                            "the original trade quantity is unknown."
                        )

                    if quantity > remaining:
                        raise ValueError(
                            "Partial exit quantity exceeds "
                            "remaining quantity."
                        )

                    if quantity >= remaining:
                        raise ValueError(
                            "This exit would close the entire position. "
                            "Use CLOSED or a full-closure event instead."
                        )

                    new_remaining = remaining - quantity

                    self.db.execute("""
                        UPDATE trades
                        SET remaining_quantity=?,
                            realized_pnl=COALESCE(realized_pnl, 0) + ?,
                            updated_at=?
                        WHERE id=?
                    """, (
                        new_remaining,
                        self._realized_pnl(trade, price, quantity),
                        utc_now(),
                        trade_id,
                    ))

                else:
                    exit_quantity = trade["remaining_quantity"]
                    if exit_quantity is None:
                        exit_quantity = trade["quantity"]
                    realized_delta = self._realized_pnl(
                        trade, price, exit_quantity
                    ) if price is not None and exit_quantity is not None else 0.0
                    outcome = self._classify_trade_outcome(
                        event_type, price, trade["entry_price"], trade["side"]
                    )
                    if outcome == "BREAKEVEN" and (
                        float(trade["realized_pnl"] or 0.0) + realized_delta > 0
                    ):
                        outcome = "WIN"
                    elif outcome == "BREAKEVEN" and (
                        float(trade["realized_pnl"] or 0.0) + realized_delta < 0
                    ):
                        outcome = "LOSS"
                    self.db.execute("""
                        UPDATE trades
                        SET status='CLOSED',
                            remaining_quantity=0,
                            realized_pnl=COALESCE(realized_pnl, 0) + ?,
                            outcome=?,
                            closed_at=?,
                            updated_at=?
                        WHERE id=?
                    """, (
                        realized_delta,
                        outcome,
                        utc_now(),
                        utc_now(),
                        trade_id,
                    ))

                cursor = self.db.execute("""
                    INSERT INTO trade_events
                    (trade_id,event_type,price,quantity,notes,created_at,idempotency_key)
                    VALUES(?,?,?,?,?,?,?)
                """, (
                    trade_id,
                    event_type,
                    price,
                    quantity,
                    notes,
                    utc_now(),
                    idempotency_key,
                ))

                self.db.commit()
                return int(cursor.lastrowid)

            except Exception:
                self.db.rollback()
                raise

    @staticmethod
    def _realized_pnl(trade, price, quantity):
        if price is None or quantity is None:
            return 0.0
        direction = 1.0 if trade["side"] == "LONG" else -1.0
        return (float(price) - float(trade["entry_price"])) * float(quantity) * direction

    @staticmethod
    def _classify_trade_outcome(event_type, price, entry, side):
        if event_type in {"TP1_CONFIRMED", "TP2_CONFIRMED", "TP3_CONFIRMED", "FULL_TP_CONFIRMED"}:
            return "WIN"
        if event_type == "BREAKEVEN_STOP_CONFIRMED":
            return "BREAKEVEN"
        if event_type in {"STOP_CONFIRMED", "STRUCTURAL_SL_CONFIRMED"}:
            return "LOSS"
        if price is None:
            return "CLOSED_UNCLASSIFIED"
        favorable = price >= entry if side == "LONG" else price <= entry
        return "WIN" if favorable else "LOSS"

    def performance(self):
        """Return resolved signal outcomes and confirmed trade accounting."""
        with self.lock:
            rows = self.db.execute(
                "SELECT * FROM trades ORDER BY id"
            ).fetchall()
            lifecycle = self.db.execute(
                "SELECT * FROM signals "
                "WHERE lifecycle_status IN ('INVALIDATED','EXPIRED') "
            ).fetchall()
            archived_lifecycle = self.db.execute(
                "SELECT symbol,side,method,engine,lifecycle_status,"
                "opportunity_count,entry_touch_count FROM opportunity_outcome_archive"
            ).fetchall()
            partial_exits = self.db.execute(
                "SELECT COUNT(*) AS n FROM trade_events "
                "WHERE event_type IN ('PARTIAL_EXIT_CONFIRMED', "
                "'TP1_PARTIAL_CONFIRMED','TP2_PARTIAL_CONFIRMED',"
                "'TP3_PARTIAL_CONFIRMED')"
            ).fetchone()["n"]

        records = [dict(row) for row in rows]
        resolved_trades = [
            row for row in records
            if row.get("status") == "CLOSED"
            and row.get("outcome") in {"WIN", "LOSS", "BREAKEVEN"}
        ]
        wins = sum(row["outcome"] == "WIN" for row in resolved_trades)
        sl_losses = sum(row["outcome"] == "LOSS" for row in resolved_trades)
        breakeven = sum(row["outcome"] == "BREAKEVEN" for row in resolved_trades)
        invalidated = sum(row["lifecycle_status"] == "INVALIDATED" for row in lifecycle)
        expired = sum(row["lifecycle_status"] == "EXPIRED" for row in lifecycle)
        invalidated += sum(
            row["opportunity_count"] for row in archived_lifecycle
            if row["lifecycle_status"] == "INVALIDATED"
        )
        expired += sum(
            row["opportunity_count"] for row in archived_lifecycle
            if row["lifecycle_status"] == "EXPIRED"
        )
        invalid_total = invalidated + expired
        total = wins + sl_losses + breakeven + invalid_total

        def new_bucket():
            return {
                "wins": 0, "losses": 0, "breakeven": 0,
                "invalidated": 0, "expired": 0,
                "confirmed_trades": 0, "open_positions": 0,
                "closed_positions": 0, "partial_exits": 0,
                "realized_gross_pnl": 0.0,
            }

        groups = {key: {} for key in ("symbol", "side", "engine", "method")}

        def group_for(key, value):
            label = str(value or "UNKNOWN")
            return groups[key].setdefault(label, new_bucket())

        trade_to_groups = {}
        for record in records:
            engine = record.get("engine") or "UNKNOWN"
            dimensions = {
                "symbol": record.get("symbol"),
                "side": record.get("side"),
                "engine": engine,
                "method": record.get("source_signal_method") or "UNLINKED",
            }
            trade_to_groups[record["id"]] = dimensions
            for key, value in dimensions.items():
                bucket = group_for(key, value)
                bucket["confirmed_trades"] += 1
                if record.get("status") == "OPEN":
                    bucket["open_positions"] += 1
                elif record.get("status") == "CLOSED":
                    bucket["closed_positions"] += 1
                bucket["realized_gross_pnl"] += float(record.get("realized_pnl") or 0.0)
                if record.get("outcome") == "WIN":
                    bucket["wins"] += 1
                elif record.get("outcome") == "LOSS":
                    bucket["losses"] += 1
                elif record.get("outcome") == "BREAKEVEN":
                    bucket["breakeven"] += 1

        with self.lock:
            partial_rows = self.db.execute("""
                SELECT t.id, t.symbol, t.side, t.engine, t.source_signal_id
                FROM trade_events AS e JOIN trades AS t ON t.id=e.trade_id
                WHERE e.event_type IN ('PARTIAL_EXIT_CONFIRMED',
                    'TP1_PARTIAL_CONFIRMED','TP2_PARTIAL_CONFIRMED',
                    'TP3_PARTIAL_CONFIRMED')
            """).fetchall()
            signal_engine_rows = self.db.execute(
                "SELECT id, symbol, side, method, payload, lifecycle_status "
                "FROM signals WHERE lifecycle_status IN ('INVALIDATED','EXPIRED')"
            ).fetchall()
            archived_rows = self.db.execute(
                "SELECT symbol,side,method,engine,lifecycle_status,"
                "opportunity_count,entry_touch_count FROM opportunity_outcome_archive"
            ).fetchall()

        for row in partial_rows:
            for key, value in trade_to_groups.get(row["id"], {}).items():
                group_for(key, value)["partial_exits"] += 1

        for signal in signal_engine_rows:
            try:
                payload = json.loads(signal["payload"] or "{}")
            except (TypeError, json.JSONDecodeError):
                payload = {}
            engine = payload.get("engine")
            if not engine:
                engine = "4H" if str(signal["method"] or "").startswith("4H") else "SWING"
            dimensions = {
                "symbol": signal["symbol"],
                "side": signal["side"],
                "engine": engine,
                "method": signal["method"],
            }
            for key, value in dimensions.items():
                group_for(key, value)["invalidated" if signal["lifecycle_status"] == "INVALIDATED" else "expired"] += 1

        for signal in archived_rows:
            dimensions = {
                "symbol": signal["symbol"],
                "side": signal["side"],
                "engine": signal["engine"],
                "method": signal["method"],
            }
            for key, value in dimensions.items():
                bucket = group_for(key, value)
                bucket["invalidated" if signal["lifecycle_status"] == "INVALIDATED" else "expired"] += int(signal["opportunity_count"])

        def finalize(bucket):
            trade_outcomes = bucket["wins"] + bucket["losses"] + bucket["breakeven"]
            invalid_count = bucket["invalidated"] + bucket["expired"]
            opportunity_count = trade_outcomes + invalid_count
            return {
                **bucket,
                "trades": trade_outcomes,
                "resolved_outcomes": trade_outcomes,
                "trade_outcomes": trade_outcomes,
                "opportunities": opportunity_count,
                "loss_count": bucket["losses"],
                "invalid": invalid_count,
                "win_rate": bucket["wins"] / trade_outcomes * 100 if trade_outcomes else None,
                "loss_rate": bucket["losses"] / trade_outcomes * 100 if trade_outcomes else None,
                "breakeven_rate": bucket["breakeven"] / trade_outcomes * 100 if trade_outcomes else None,
                "invalid_rate": invalid_count / opportunity_count * 100 if opportunity_count else 0.0,
            }

        groups = {key: {label: finalize(bucket) for label, bucket in values.items()}
                  for key, values in groups.items()}
        closed_count = sum(record.get("status") == "CLOSED" for record in records)
        open_count = sum(record.get("status") == "OPEN" for record in records)
        gross_pnl = sum(float(row.get("realized_pnl") or 0.0) for row in records)
        trade_outcomes = wins + sl_losses + breakeven
        return {
            "trades": len(resolved_trades),
            "trade_outcomes": trade_outcomes,
            "confirmed_trades": len(records),
            "open_positions": open_count,
            "closed_positions": closed_count,
            "partial_exits": int(partial_exits),
            "opportunities": total,
            "resolved_outcomes": trade_outcomes,
            "wins": wins,
            "losses": sl_losses,
            "loss_count": sl_losses,
            "breakeven": breakeven,
            "invalid": invalid_total,
            "win_rate": wins / trade_outcomes * 100 if trade_outcomes else None,
            "loss_rate": sl_losses / trade_outcomes * 100 if trade_outcomes else None,
            "breakeven_rate": breakeven / trade_outcomes * 100 if trade_outcomes else None,
            "realized_gross_pnl": gross_pnl,
            "realized_pnl": gross_pnl,
            "invalidated": invalidated,
            "expired": expired,
            "archived_opportunities": sum(row["opportunity_count"] for row in archived_lifecycle),
            "invalid_rate": invalid_total / total * 100 if total else 0.0,
            "by": groups,
        }

    def trade_events(self, trade_id):
        """Return trade events oldest first."""
        with self.lock:
            rows = self.db.execute(
                "SELECT * FROM trade_events "
                "WHERE trade_id=? ORDER BY id ASC",
                (trade_id,),
            ).fetchall()

            return [dict(row) for row in rows]

    def edge_report(self, *, candidate_min_samples=10, prior_window=20, recent_window=10, month=None):
        """Rank review candidates from confirmed wins and retain losses as checks."""
        if month is not None:
            try:
                month_start = datetime.strptime(month, "%Y-%m").date()
            except (TypeError, ValueError) as exc:
                raise ValueError("Month must use YYYY-MM format.") from exc
            if month_start.strftime("%Y-%m") != month:
                raise ValueError("Month must use YYYY-MM format.")
            month_end = (
                month_start.replace(year=month_start.year + 1, month=1)
                if month_start.month == 12
                else month_start.replace(month=month_start.month + 1)
            )
            month_filter = " AND date(COALESCE(closed_at,updated_at,created_at)) < ?"
            month_params = (month_end.isoformat(),)
        else:
            month_filter = ""
            month_params = ()
        with self.lock:
            rows = self.db.execute("""
                SELECT id,symbol,side,entry_price,quantity,stop_price,
                       initial_stop_price,realized_pnl,outcome,status,engine,
                       source_signal_method,source_signal_snapshot,created_at,closed_at
                FROM trades
                WHERE status='CLOSED' AND outcome IN ('WIN','LOSS','BREAKEVEN')
            """ + month_filter + " ORDER BY COALESCE(closed_at,updated_at,created_at),id",
                month_params,
            ).fetchall()

        cohorts = {}
        decay_groups = {}
        all_records = []
        period_records = []
        for raw in rows:
            row = dict(raw)
            try:
                snapshot = json.loads(row.get("source_signal_snapshot") or "{}")
            except (TypeError, json.JSONDecodeError):
                snapshot = {}
            method = row.get("source_signal_method") or snapshot.get("method") or "UNLINKED"
            engine = row.get("engine") or snapshot.get("engine") or "UNKNOWN"
            grade = snapshot.get("grade") or "UNKNOWN"
            risk_per_unit = abs(float(row.get("entry_price") or 0) - float(
                row.get("initial_stop_price") or row.get("stop_price") or 0
            ))
            quantity = float(row.get("quantity") or 0)
            risk_amount = risk_per_unit * quantity
            pnl = float(row.get("realized_pnl") or 0)
            gross_r = pnl / risk_amount if risk_amount > 0 else None
            item = {
                "id": int(row["id"]), "symbol": row.get("symbol") or "UNKNOWN",
                "side": row.get("side") or "UNKNOWN", "method": method,
                "engine": engine, "grade": grade, "outcome": row["outcome"],
                "gross_pnl": pnl, "gross_r": gross_r,
                "closed_at": row.get("closed_at") or row.get("created_at"),
            }
            all_records.append(item)
            item_month = str(item["closed_at"] or "")[:7]
            if month is None or item_month == month:
                period_records.append(item)
                key = (method, engine, item["symbol"], item["side"], grade)
                cohorts.setdefault(key, []).append(item)
            decay_key = (method, engine, item["symbol"], item["side"])
            decay_groups.setdefault(decay_key, []).append(item)

        def summarize(records):
            count = len(records)
            wins = sum(item["outcome"] == "WIN" for item in records)
            losses = sum(item["outcome"] == "LOSS" for item in records)
            breakeven = sum(item["outcome"] == "BREAKEVEN" for item in records)
            pnls = [item["gross_pnl"] for item in records]
            r_values = [item["gross_r"] for item in records if item["gross_r"] is not None]
            positive = sum(value for value in pnls if value > 0)
            negative = abs(sum(value for value in pnls if value < 0))
            cumulative_r = 0.0
            peak_r = 0.0
            max_drawdown_r = 0.0
            for value in r_values:
                cumulative_r += value
                peak_r = max(peak_r, cumulative_r)
                max_drawdown_r = max(max_drawdown_r, peak_r - cumulative_r)
            return {
                "sample_size": count, "wins": wins, "losses": losses,
                "breakeven": breakeven,
                "win_rate": wins / count * 100 if count else 0.0,
                "gross_expectancy_r": sum(r_values) / len(r_values) if r_values else None,
                "gross_r_sample_size": len(r_values),
                "max_drawdown_r": max_drawdown_r if r_values else None,
                "gross_profit_factor": positive / negative if negative else None,
                "gross_profit": positive, "gross_loss": negative,
            }

        candidates = []
        for key, records in cohorts.items():
            stats = summarize(records)
            expectancy = stats["gross_expectancy_r"]
            stats.update({
                "method": key[0], "engine": key[1], "symbol": key[2],
                "side": key[3], "grade": key[4],
                "candidate": bool(
                    stats["gross_r_sample_size"] >= candidate_min_samples
                    and stats["wins"] > 0
                    and expectancy is not None and expectancy > 0
                    and (stats["gross_profit_factor"] is None or stats["gross_profit_factor"] > 1)
                ),
                "evidence": "LIMITED" if stats["sample_size"] < 20 else "LARGER SAMPLE",
            })
            if stats["wins"]:
                candidates.append(stats)
        candidates.sort(
            key=lambda row: (
                row["candidate"],
                row["gross_expectancy_r"] if row["gross_expectancy_r"] is not None else -math.inf,
                row["wins"],
            ),
            reverse=True,
        )

        breakdowns = {}
        # Monthly reports must describe that month. The full history remains
        # available for the decay comparison, which needs prior observations.
        breakdown_records = period_records if month is not None else all_records
        for dimension in ("symbol", "side", "engine", "method"):
            grouped = {}
            for item in breakdown_records:
                label = str(item.get(dimension) or "UNKNOWN")
                grouped.setdefault(label, []).append(item)
            breakdowns[dimension] = []
            for label, records in sorted(grouped.items()):
                stats = summarize(records)
                stats[dimension] = label
                breakdowns[dimension].append(stats)

        decay_reviews = []
        min_decay_sample = prior_window + recent_window
        for (method, engine, symbol, side), records in decay_groups.items():
            r_records = [item for item in records if item["gross_r"] is not None]
            if len(r_records) < min_decay_sample:
                continue
            prior = r_records[-min_decay_sample:-recent_window]
            recent = r_records[-recent_window:]
            prior_mean = sum(item["gross_r"] for item in prior) / len(prior)
            recent_mean = sum(item["gross_r"] for item in recent) / len(recent)
            if prior_mean > 0 and recent_mean <= 0:
                decay_reviews.append({
                    "method": method, "engine": engine,
                    "symbol": symbol, "side": side,
                    "prior_sample": len(prior), "recent_sample": len(recent),
                    "prior_gross_expectancy_r": prior_mean,
                    "recent_gross_expectancy_r": recent_mean,
                    "last_trade_id": r_records[-1]["id"],
                    "flag": "REVIEW_RECENT_DECAY",
                })

        total = summarize(period_records)
        return {
            "month": month,
            "status": "INSUFFICIENT_DATA" if len(period_records) < candidate_min_samples else "REVIEW",
            "closed_confirmed_trades": len(period_records),
            "candidate_min_samples": candidate_min_samples,
            "decay_window": {"prior": prior_window, "recent": recent_window,
                             "minimum_total": min_decay_sample},
            "overall": total,
            "breakdowns": breakdowns,
            "candidate_patterns": candidates[:10],
            "decay_reviews": decay_reviews,
            "net_metrics_available": False,
        }

    def monthly_opportunity_summary(self, month):
        """Summarize terminal opportunities for a month, separate from trades."""
        try:
            month_start = datetime.strptime(month, "%Y-%m").date()
        except (TypeError, ValueError) as exc:
            raise ValueError("Month must use YYYY-MM format.") from exc
        if month_start.strftime("%Y-%m") != month:
            raise ValueError("Month must use YYYY-MM format.")
        month_end = (
            month_start.replace(year=month_start.year + 1, month=1)
            if month_start.month == 12
            else month_start.replace(month=month_start.month + 1)
        )
        params = (month_start.isoformat(), month_end.isoformat())
        with self.lock:
            archived = self.db.execute("""
                SELECT lifecycle_status, SUM(opportunity_count) AS count,
                       SUM(entry_touch_count) AS entry_touches
                FROM opportunity_outcome_archive
                WHERE month = ?
                GROUP BY lifecycle_status
            """, (month,)).fetchall()
            current = self.db.execute("""
                SELECT s.lifecycle_status, COUNT(*) AS count,
                       SUM(CASE WHEN EXISTS (
                           SELECT 1 FROM market_touch_events AS m
                           WHERE m.owner_type='SIGNAL' AND m.owner_id=s.id
                             AND m.event_type='ENTRY_ZONE_TOUCH'
                       ) THEN 1 ELSE 0 END) AS entry_touches
                FROM signals AS s
                WHERE s.lifecycle_status IN ('INVALIDATED','EXPIRED')
                  AND date(COALESCE(s.updated_at,s.created_at)) >= ?
                  AND date(COALESCE(s.updated_at,s.created_at)) < ?
                GROUP BY s.lifecycle_status
            """, params).fetchall()

        totals = {
            "invalidated": {"count": 0, "observed_entry_touches": 0},
            "expired": {"count": 0, "observed_entry_touches": 0},
        }
        for row in [*archived, *current]:
            key = str(row["lifecycle_status"]).lower()
            if key not in totals:
                continue
            totals[key]["count"] += int(row["count"] or 0)
            totals[key]["observed_entry_touches"] += int(row["entry_touches"] or 0)
        return totals

    def update_best(self, trade_id, best):
        if (
            not isinstance(best, (int, float))
            or not math.isfinite(best)
            or best <= 0
        ):
            raise ValueError(
                "Best favourable price must be positive and finite."
            )

        with self.lock:
            self.db.execute("""
                UPDATE trades
                SET best_favourable=?,
                    updated_at=?
                WHERE id=?
            """, (
                best,
                utc_now(),
                trade_id,
            ))
            self.db.commit()

    def record_run(self, status, summary, started):
        with self.lock:
            self.db.execute("""
                INSERT INTO scan_runs
                (started_at,finished_at,status,summary)
                VALUES(?,?,?,?)
            """, (
                started,
                utc_now(),
                status,
                json.dumps(summary),
            ))
            cutoff = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
            self.db.execute("DELETE FROM scan_runs WHERE started_at < ?", (cutoff,))
            self.db.commit()

    def archive_terminal_opportunities_before(self, month_start):
        """Keep monthly aggregate outcomes, then remove terminal signal detail."""
        cutoff = month_start.isoformat() if hasattr(month_start, "isoformat") else str(month_start)
        with self.lock:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                rows = self.db.execute("""
                    SELECT id, symbol, side, method, lifecycle_status, payload,
                           COALESCE(updated_at, created_at) AS terminal_at
                    FROM signals
                    WHERE lifecycle_status IN ('INVALIDATED','EXPIRED')
                      AND COALESCE(updated_at, created_at) < ?
                """, (cutoff,)).fetchall()
                archived_at = utc_now()
                signal_ids = []
                for row in rows:
                    try:
                        payload = json.loads(row["payload"] or "{}")
                    except (TypeError, ValueError):
                        payload = {}
                    method = row["method"] or "UNKNOWN"
                    engine = payload.get("engine") or (
                        "4H" if method.startswith("4H") else "SWING"
                    )
                    month = (row["terminal_at"] or row["created_at"])[:7]
                    entry_touched = self.db.execute("""
                        SELECT 1 FROM market_touch_events
                        WHERE owner_type='SIGNAL' AND owner_id=?
                          AND event_type='ENTRY_ZONE_TOUCH' LIMIT 1
                    """, (row["id"],)).fetchone() is not None
                    self.db.execute("""
                        INSERT INTO opportunity_outcome_archive
                        (month,symbol,side,method,engine,lifecycle_status,
                         opportunity_count,entry_touch_count,archived_at)
                        VALUES(?,?,?,?,?,?,1,?,?)
                        ON CONFLICT(month,symbol,side,method,engine,lifecycle_status)
                        DO UPDATE SET
                          opportunity_count=opportunity_outcome_archive.opportunity_count+1,
                          entry_touch_count=opportunity_outcome_archive.entry_touch_count+excluded.entry_touch_count,
                          archived_at=excluded.archived_at
                    """, (month, row["symbol"] or "UNKNOWN", row["side"] or "UNKNOWN",
                          method, engine, row["lifecycle_status"], int(entry_touched), archived_at))
                    signal_ids.append(int(row["id"]))

                if signal_ids:
                    placeholders = ",".join("?" for _ in signal_ids)
                    self.db.execute(
                        "UPDATE trades SET source_signal_method=("
                        "SELECT method FROM signals WHERE signals.id=trades.source_signal_id) "
                        "WHERE source_signal_id IN (" + placeholders + ") "
                        "AND source_signal_method IS NULL",
                        signal_ids,
                    )
                    self.db.execute(
                        f"DELETE FROM signal_events WHERE signal_id IN ({placeholders})",
                        signal_ids,
                    )
                    self.db.execute(
                        "DELETE FROM market_touch_events WHERE owner_type='SIGNAL' "
                        f"AND owner_id IN ({placeholders})",
                        signal_ids,
                    )
                    self.db.execute(
                        f"DELETE FROM signals WHERE id IN ({placeholders})",
                        signal_ids,
                    )
                    for signal_id in signal_ids:
                        self.db.execute(
                            "DELETE FROM notification_deliveries WHERE dedupe_key LIKE ? "
                            "OR dedupe_key LIKE ? OR dedupe_key LIKE ?",
                            (f"signal:{signal_id}:%", f"signal-lifecycle:{signal_id}:%",
                             f"market-touch:SIGNAL:{signal_id}:%"),
                        )
                self.db.commit()
                return len(signal_ids)
            except Exception:
                self.db.rollback()
                raise

    def close(self):
        with self.lock:
            self.db.close()
