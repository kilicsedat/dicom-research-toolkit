"""Background job queue with cancel and retry. Handlers are plain callables, so
processing logic stays independent of the UI."""
from __future__ import annotations

import threading
import traceback
from typing import Callable

from ..storage.db import Database

# handler(params, cancel_event, report_progress(0..1)) -> None
Handler = Callable[[dict, threading.Event, Callable[[float], None]], None]


class JobQueue:
    def __init__(self, db: Database) -> None:
        self._db = db
        self._handlers: dict[str, Handler] = {}
        self._cancel: dict[int, threading.Event] = {}
        self._lock = threading.Lock()

    def register(self, kind: str, handler: Handler) -> None:
        self._handlers[kind] = handler

    def submit(self, kind: str, params: dict | None = None) -> int:
        if kind not in self._handlers:
            raise KeyError(f"no handler registered for {kind!r}")
        return self._db.add_job(kind, params)

    def cancel(self, job_id: int) -> None:
        with self._lock:
            ev = self._cancel.get(job_id)
        if ev:
            ev.set()

    def run_job(self, job_id: int) -> str:
        """Run one job synchronously (call from a worker thread). Returns final status."""
        import json
        job = self._db.get_job(job_id)
        if job is None:
            raise KeyError(job_id)
        ev = threading.Event()
        with self._lock:
            self._cancel[job_id] = ev
        self._db.update_job(job_id, status="running", progress=0.0)
        try:
            self._handlers[job["kind"]](
                json.loads(job["params"]), ev,
                lambda p: self._db.update_job(job_id, progress=max(0.0, min(1.0, p))))
            status = "cancelled" if ev.is_set() else "done"
            self._db.update_job(job_id, status=status,
                                progress=1.0 if status == "done" else None)
        except Exception:  # noqa: BLE001 - record any handler failure
            status = "failed"
            self._db.update_job(job_id, status=status, error=traceback.format_exc(limit=5))
        finally:
            with self._lock:
                self._cancel.pop(job_id, None)
        return status

    def retry(self, job_id: int) -> None:
        job = self._db.get_job(job_id)
        if job and job["status"] in ("failed", "cancelled"):
            self._db.update_job(job_id, status="queued", progress=0.0)
