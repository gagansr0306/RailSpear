"""SQLite storage for analysed trips."""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS trips (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL,
    raw_csv TEXT NOT NULL,
    config TEXT NOT NULL,
    result TEXT NOT NULL,
    score INTEGER NOT NULL,
    max_speed REAL, avg_speed REAL, distance REAL, duration REAL, idle_time REAL,
    n_overspeed INTEGER, n_brake INTEGER, n_accel INTEGER, n_idle INTEGER
)
"""
SUMMARY_COLUMNS = ("id, name, created_at, score, max_speed, avg_speed, distance, duration, idle_time, "
                   "n_overspeed, n_brake, n_accel, n_idle")


@contextmanager
def connect(path: str):
    """Open the database, commit on success, and always close the file (needed on Windows)."""
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def init_db(path: str) -> None:
    with connect(path) as conn:
        conn.execute(SCHEMA)


def _counts(result: dict) -> dict:
    def n(kind):
        return sum(1 for e in result["events"] if e["type"] == kind)
    return {"n_overspeed": n("Overspeed"), "n_brake": n("Harsh braking"),
            "n_accel": n("Harsh acceleration"), "n_idle": n("Prolonged idle")}


def save_trip(path: str, name: str, raw_csv: str, result: dict) -> int:
    """Insert a trip, or replace the earlier trip that has the same name."""
    m = result["metrics"]
    values = {
        "name": name, "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "raw_csv": raw_csv, "config": json.dumps(result["config"]), "result": json.dumps(result),
        "score": result["score"], "max_speed": m["max"], "avg_speed": m["avg"], "distance": m["dist"],
        "duration": m["dur"], "idle_time": m["idle"], **_counts(result),
    }
    cols = ", ".join(values)
    marks = ", ".join(f":{k}" for k in values)
    updates = ", ".join(f"{k}=excluded.{k}" for k in values if k != "name")
    with connect(path) as conn:
        conn.execute(f"INSERT INTO trips ({cols}) VALUES ({marks}) ON CONFLICT(name) DO UPDATE SET {updates}", values)
        return conn.execute("SELECT id FROM trips WHERE name = ?", (name,)).fetchone()["id"]


def list_trips(path: str) -> list[dict]:
    with connect(path) as conn:
        rows = conn.execute(f"SELECT {SUMMARY_COLUMNS} FROM trips ORDER BY created_at, id").fetchall()
    return [dict(r) for r in rows]


def get_trip(path: str, trip_id: int):
    with connect(path) as conn:
        row = conn.execute("SELECT * FROM trips WHERE id = ?", (trip_id,)).fetchone()
    return dict(row) if row else None


def delete_trip(path: str, trip_id: int) -> bool:
    with connect(path) as conn:
        return conn.execute("DELETE FROM trips WHERE id = ?", (trip_id,)).rowcount > 0


def delete_all(path: str) -> None:
    with connect(path) as conn:
        conn.execute("DELETE FROM trips")