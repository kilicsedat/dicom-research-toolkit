"""SQLite storage for settings and job history (no patient identifiers)."""
from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    status TEXT NOT NULL,
    params TEXT NOT NULL DEFAULT '{}',
    progress REAL NOT NULL DEFAULT 0,
    error TEXT,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
"""

STATUSES = ("queued", "running", "done", "failed", "cancelled")


class Database:
    def __init__(self, path: Path | str = ":memory:") -> None:
        self._conn = sqlite3.connect(str(path))
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_SCHEMA)

    def close(self) -> None:
        self._conn.close()

    # settings
    def set_setting(self, key: str, value: object) -> None:
        self._conn.execute(
            "INSERT INTO settings(key,value) VALUES(?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, json.dumps(value)),
        )
        self._conn.commit()

    def get_setting(self, key: str, default: object = None) -> object:
        row = self._conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return json.loads(row["value"]) if row else default

    # jobs
    def add_job(self, kind: str, params: dict | None = None) -> int:
        now = time.time()
        cur = self._conn.execute(
            "INSERT INTO jobs(kind,status,params,created_at,updated_at) VALUES(?,?,?,?,?)",
            (kind, "queued", json.dumps(params or {}), now, now),
        )
        self._conn.commit()
        return int(cur.lastrowid)

    def update_job(self, job_id: int, *, status: str | None = None,
                   progress: float | None = None, error: str | None = None) -> None:
        if status is not None and status not in STATUSES:
            raise ValueError(f"bad status {status!r}")
        fields, vals = ["updated_at=?"], [time.time()]
        for name, val in (("status", status), ("progress", progress), ("error", error)):
            if val is not None:
                fields.append(f"{name}=?")
                vals.append(val)
        vals.append(job_id)
        self._conn.execute(f"UPDATE jobs SET {', '.join(fields)} WHERE id=?", vals)
        self._conn.commit()

    def get_job(self, job_id: int) -> dict | None:
        row = self._conn.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        return dict(row) if row else None

    def list_jobs(self, status: str | None = None) -> list[dict]:
        if status:
            rows = self._conn.execute(
                "SELECT * FROM jobs WHERE status=? ORDER BY id DESC", (status,))
        else:
            rows = self._conn.execute("SELECT * FROM jobs ORDER BY id DESC")
        return [dict(r) for r in rows]

    def recover_interrupted(self) -> int:
        """Restart safety: jobs left 'running' by a crash go back to 'queued'."""
        cur = self._conn.execute(
            "UPDATE jobs SET status='queued', updated_at=? WHERE status='running'",
            (time.time(),))
        self._conn.commit()
        return cur.rowcount
