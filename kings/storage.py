import json
import math
import sqlite3
import threading
from pathlib import Path

from .config import settings
from .models import utc_now
from .trade_rules import validate_trade


ALLOWED_EVENTS = {
    "PARTIAL_EXIT_CONFIRMED",
    "STOP_CONFIRMED",
    "FULL_TP_CONFIRMED",
    "CLOSED",
}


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
            """)

            columns = {
                row["name"]
                for row in self.db.execute(
                    "PRAGMA table_info(trades)"
                ).fetchall()
            }

            if "remaining_quantity" not in columns:
                self.db.execute(
                    "ALTER TABLE trades ADD COLUMN remaining_quantity REAL"
                )
                self.db.execute("""
                    UPDATE trades
                    SET remaining_quantity = quantity
                    WHERE status = 'OPEN'
                """)

            self.db.commit()

    def add_signal(self, candidate):
        payload = candidate.to_dict()
        key = (
            f"{payload['symbol']}:{payload['side']}:"
            f"{payload['method']}:{payload['source_candle_close']}"
        )

        with self.lock:
            cur = self.db.execute("""
                INSERT OR IGNORE INTO signals
                (signal_key,symbol,side,method,status,payload,created_at)
                VALUES(?,?,?,?,?,?,?)
            """, (
                key,
                payload["symbol"],
                payload["side"],
                payload["method"],
                payload["status"],
                json.dumps(payload),
                payload["created_at"],
            ))
            self.db.commit()
            return cur.rowcount == 1

    def recent_signals(self, limit=50):
        with self.lock:
            rows = self.db.execute(
                "SELECT * FROM signals ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [dict(row) for row in rows]

    def add_trade(self, data):
        validate_trade(
            data["symbol"],
            data["side"],
            data["entry_price"],
            data.get("quantity"),
            data["stop_price"],
            data["targets"],
        )

        quantity = data.get("quantity")
        now = utc_now()

        with self.lock:
            cur = self.db.execute("""
                INSERT INTO trades
                (symbol,side,entry_price,quantity,remaining_quantity,
                 stop_price,targets,status,source_signal_id,notes,
                 created_at,updated_at)
                VALUES(?,?,?,?,?,?,?,'OPEN',?,?,?,?)
            """, (
                data["symbol"],
                data["side"],
                data["entry_price"],
                quantity,
                quantity,
                data["stop_price"],
                json.dumps(data["targets"]),
                data.get("source_signal_id"),
                data.get("notes", ""),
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

    def event(self, trade_id, event_type, price=None,
              quantity=None, notes=""):

        if event_type not in ALLOWED_EVENTS:
            raise ValueError("Unsupported trade event type.")

        if price is not None:
            if (
                not isinstance(price, (int, float))
                or not math.isfinite(price)
                or price <= 0
            ):
                raise ValueError("Event price must be a positive finite number.")

        if quantity is not None:
            if (
                not isinstance(quantity, (int, float))
                or not math.isfinite(quantity)
                or quantity <= 0
            ):
                raise ValueError("Event quantity must be a positive finite number.")

        if event_type == "PARTIAL_EXIT_CONFIRMED":
            if price is None or quantity is None:
                raise ValueError(
                    "A confirmed partial exit requires both price and quantity."
                )

        with self.lock:
            try:
                self.db.execute("BEGIN IMMEDIATE")

                trade = self.db.execute(
                    "SELECT * FROM trades WHERE id=?",
                    (trade_id,),
                ).fetchone()

                if not trade:
                    raise ValueError("Trade not found.")

                if trade["status"] != "OPEN":
                    raise ValueError("Trade is already closed.")

                if event_type == "PARTIAL_EXIT_CONFIRMED":
                    remaining = trade["remaining_quantity"]

                    if remaining is None:
                        raise ValueError(
                            "Cannot record a partial exit because the "
                            "original trade quantity is unknown."
                        )

                    if quantity > remaining:
                        raise ValueError(
                            "Partial exit quantity exceeds remaining quantity."
                        )

                    if quantity >= remaining:
                        raise ValueError(
                            "This exit would close the entire position. "
                            "Use CLOSED or a full-closure event instead."
                        )

                    new_remaining = remaining - quantity

                    self.db.execute("""
                        UPDATE trades
                        SET remaining_quantity=?, updated_at=?
                        WHERE id=?
                    """, (new_remaining, utc_now(), trade_id))

                else:
                    self.db.execute("""
                        UPDATE trades
                        SET status='CLOSED',
                            remaining_quantity=0,
                            updated_at=?
                        WHERE id=?
                    """, (utc_now(), trade_id))

                self.db.execute("""
                    INSERT INTO trade_events
                    (trade_id,event_type,price,quantity,notes,created_at)
                    VALUES(?,?,?,?,?,?)
                """, (
                    trade_id,
                    event_type,
                    price,
                    quantity,
                    notes,
                    utc_now(),
                ))

                self.db.commit()

            except Exception:
                self.db.rollback()
                raise

    def trade_events(self, trade_id):
        """Return the recorded event history for one trade, oldest first."""
        with self.lock:
            rows = self.db.execute(
                "SELECT * FROM trade_events WHERE trade_id=? ORDER BY id ASC",
                (trade_id,),
            ).fetchall()
            return [dict(row) for row in rows]

    def update_best(self, trade_id, best):
        if (
            not isinstance(best, (int, float))
            or not math.isfinite(best)
            or best <= 0
        ):
            raise ValueError("Best favourable price must be positive and finite.")

        with self.lock:
            self.db.execute("""
                UPDATE trades
                SET best_favourable=?,updated_at=?
                WHERE id=?
            """, (best, utc_now(), trade_id))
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
            self.db.commit()

    def close(self):
        with self.lock:
            self.db.close()
