"""SQLite report store. The original CSV is imported exactly once per database."""

import csv
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]
HAZARD_FILE = BASE_DIR / "data/hazards/hazard_reports.csv"
RISK_HALF_LIFE_HOURS = 12


def connect():
    path = Path(os.getenv("HYDRA_DB", BASE_DIR / "data/hazards/hydra.sqlite3"))
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    return db


def initialize_file():
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS reports(
         report_id TEXT PRIMARY KEY, latitude REAL NOT NULL, longitude REAL NOT NULL,
         severity REAL CHECK(severity BETWEEN 0 AND 1), radius REAL CHECK(radius>0),
         source_type TEXT, status TEXT, reported_at TEXT, expires_at TEXT)""")
        db.execute("CREATE INDEX IF NOT EXISTS expiry ON reports(expires_at)")
        if not db.execute("PRAGMA user_version").fetchone()[0]:
            if HAZARD_FILE.exists():
                with HAZARD_FILE.open(encoding="utf-8-sig", newline="") as f:
                    for r in csv.DictReader(f):
                        for key in ["reported_at", "expires_at"]:
                            stamp = datetime.fromisoformat(r[key])
                            if stamp.tzinfo is None:
                                stamp = stamp.replace(tzinfo=timezone.utc)
                            r[key] = stamp.astimezone(timezone.utc).isoformat(
                                timespec="microseconds"
                            )
                        db.execute(
                            """INSERT INTO reports VALUES(:report_id,:latitude,:longitude,
                            :severity,:radius,:source_type,:status,:reported_at,:expires_at)""",
                            r,
                        )
            db.execute("PRAGMA user_version=1")


def calculate_decayed_risk(original_severity, reported_at, current_time):
    age = max(0, (current_time - reported_at).total_seconds() / 3600)
    return original_severity * 2 ** (-age / RISK_HALF_LIFE_HOURS), age


def load_active_reports(now=None):
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    stamp = now.isoformat(timespec="microseconds")
    with closing(connect()) as db:
        rows = db.execute(
            """SELECT * FROM reports WHERE status='active'
          AND reported_at<=? AND expires_at>? ORDER BY reported_at DESC""",
            (stamp, stamp),
        ).fetchall()
    result = []
    for row in rows:
        r = dict(row)
        for key in ["reported_at", "expires_at"]:
            r[key] = datetime.fromisoformat(r[key])
        r["current_risk"], r["age_hours"] = calculate_decayed_risk(
            r["severity"], r["reported_at"], now
        )
        result.append(r)
    return result


def add_demo_reports():
    initialize_file()
    now = datetime.now(timezone.utc)
    with closing(connect()) as db, db:
        for name, lat, lon, s, r in [
            ("DEMO-1", 17.4496259, 78.3958652, 0.95, 110),
            ("DEMO-2", 17.452, 78.397, 0.8, 120),
        ]:
            db.execute(
                "INSERT OR REPLACE INTO reports VALUES(?,?,?,?,?,?,?,?,?)",
                (
                    name,
                    lat,
                    lon,
                    s,
                    r,
                    "simulated",
                    "active",
                    now.isoformat(timespec="microseconds"),
                    (now + timedelta(hours=24)).isoformat(timespec="microseconds"),
                ),
            )


if __name__ == "__main__":
    add_demo_reports()
    print("Refreshed two simulated reports for 24 hours.")
