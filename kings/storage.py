import sqlite3, json
from pathlib import Path
from .config import settings
from .models import utc_now

class Store:
    def __init__(self):
        p = Path(settings.kings_db_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(p), check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self._init()

    def _init(self):
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS signals(
          id INTEGER PRIMARY KEY AUTOINCREMENT, signal_key TEXT UNIQUE,
          symbol TEXT, side TEXT, method TEXT, status TEXT, payload TEXT,
          created_at TEXT, last_alert TEXT
        );
        CREATE TABLE IF NOT EXISTS trades(
          id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT, side TEXT,
          entry_price REAL, quantity REAL, stop_price REAL, targets TEXT,
          best_favourable REAL, status TEXT, source_signal_id INTEGER,
          notes TEXT, created_at TEXT, updated_at TEXT
        );
        CREATE TABLE IF NOT EXISTS trade_events(
          id INTEGER PRIMARY KEY AUTOINCREMENT, trade_id INTEGER,
          event_type TEXT, price REAL, quantity REAL, notes TEXT, created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS scan_runs(
          id INTEGER PRIMARY KEY AUTOINCREMENT, started_at TEXT,
          finished_at TEXT, status TEXT, summary TEXT
        );
        """)
        self.db.commit()

    def add_signal(self, candidate):
        p = candidate.to_dict()
        key = f"{p['symbol']}:{p['side']}:{p['method']}:{p['source_candle_close']}"
        cur = self.db.execute("""INSERT OR IGNORE INTO signals
          (signal_key,symbol,side,method,status,payload,created_at)
          VALUES(?,?,?,?,?,?,?)""",
          (key,p["symbol"],p["side"],p["method"],p["status"],json.dumps(p),p["created_at"]))
        self.db.commit()
        return cur.rowcount == 1

    def recent_signals(self, limit=50):
        rows = self.db.execute("SELECT * FROM signals ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(x) for x in rows]

    def add_trade(self, data):
        cur = self.db.execute("""INSERT INTO trades
          (symbol,side,entry_price,quantity,stop_price,targets,status,source_signal_id,notes,created_at,updated_at)
          VALUES(?,?,?,?,?,?, 'OPEN',?,?,?,?)""",
          (data["symbol"],data["side"],data["entry_price"],data.get("quantity"),
           data["stop_price"],json.dumps(data["targets"]),data.get("source_signal_id"),
           data.get("notes",""),utc_now(),utc_now()))
        trade_id = cur.lastrowid
        self.db.execute("INSERT INTO trade_events(trade_id,event_type,notes,created_at) VALUES(?,?,?,?)",
                        (trade_id,"USER_CONFIRMED_FILL",data.get("notes",""),utc_now()))
        self.db.commit()
        return trade_id

    def trades(self, open_only=False):
        q = "SELECT * FROM trades" + (" WHERE status='OPEN'" if open_only else "") + " ORDER BY id DESC"
        rows = self.db.execute(q).fetchall()
        return [dict(x) for x in rows]

    def event(self, trade_id, event_type, price=None, quantity=None, notes=""):
        row = self.db.execute("SELECT id FROM trades WHERE id=?", (trade_id,)).fetchone()
        if not row: raise ValueError("Trade not found")
        self.db.execute("INSERT INTO trade_events(trade_id,event_type,price,quantity,notes,created_at) VALUES(?,?,?,?,?,?)",
                        (trade_id,event_type,price,quantity,notes,utc_now()))
        if event_type in ("CLOSED","STOP_CONFIRMED","FULL_TP_CONFIRMED"):
            self.db.execute("UPDATE trades SET status='CLOSED',updated_at=? WHERE id=?", (utc_now(),trade_id))
        self.db.commit()

    def update_best(self, trade_id, best):
        self.db.execute("UPDATE trades SET best_favourable=?,updated_at=? WHERE id=?",
                        (best,utc_now(),trade_id))
        self.db.commit()

    def record_run(self, status, summary, started):
        self.db.execute("INSERT INTO scan_runs(started_at,finished_at,status,summary) VALUES(?,?,?,?)",
                        (started,utc_now(),status,json.dumps(summary)))
        self.db.commit()
