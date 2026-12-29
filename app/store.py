"""SQLite storage for work orders and chat sessions, so both survive an API restart."""
import json
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

from .data import IST

SCHEMA = """
CREATE TABLE IF NOT EXISTS work_orders (
  id INTEGER PRIMARY KEY AUTOINCREMENT, building_id TEXT, sop_id TEXT, priority TEXT, team TEXT,
  summary TEXT, evidence TEXT, incident_start TEXT, session_id TEXT, created_at TEXT,
  UNIQUE (building_id, sop_id, incident_start)
);
CREATE TABLE IF NOT EXISTS turns (
  id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT, message TEXT, answer TEXT, results TEXT
);
CREATE INDEX IF NOT EXISTS turns_session ON turns (session_id, id);
"""


class Store:
    def __init__(self, path: str):
        self.path = path
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db, db:
            db.executescript(SCHEMA)

    def _connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    def add_work_order(self, **f) -> tuple[dict, bool]:
        """Returns (order, created). The same incident never gets a second order."""
        f["created_at"] = datetime.now(IST).isoformat(timespec="seconds")
        with closing(self._connect()) as db, db:
            cur = db.execute(
                "INSERT OR IGNORE INTO work_orders (building_id, sop_id, priority, team, summary, evidence, incident_start, session_id, created_at) "
                "VALUES (:building_id, :sop_id, :priority, :team, :summary, :evidence, :incident_start, :session_id, :created_at)", f)
            row = db.execute("SELECT * FROM work_orders WHERE building_id=:building_id AND sop_id=:sop_id AND incident_start=:incident_start", f).fetchone()
            return self._order(row), cur.rowcount == 1

    def work_orders(self) -> list[dict]:
        with closing(self._connect()) as db:
            return [self._order(r) for r in db.execute("SELECT * FROM work_orders ORDER BY id")]

    @staticmethod
    def _order(row) -> dict:
        d = dict(row)
        return {"work_order_id": f"WO-{d.pop('id'):04d}", **d}

    def add_turn(self, session_id: str, message: str, answer: str, results: list[dict]):
        with closing(self._connect()) as db, db:
            db.execute("INSERT INTO turns (session_id, message, answer, results) VALUES (?,?,?,?)",
                       (session_id, message, answer, json.dumps(results, ensure_ascii=False)))

    def turns(self, session_id: str) -> list[dict]:
        with closing(self._connect()) as db:
            rows = db.execute("SELECT message, answer, results FROM turns WHERE session_id=? ORDER BY id", (session_id,))
            return [{**dict(r), "results": json.loads(r["results"])} for r in rows]
