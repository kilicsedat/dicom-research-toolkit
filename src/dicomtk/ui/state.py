"""Shared application state (one per running app). Lives in the GUI thread."""
from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from ..profiling.profiler import build_frame, profile
from ..storage.db import Database


class AppState(QObject):
    changed = Signal()       # dataset replaced
    jobs_changed = Signal()  # job history changed

    def __init__(self, data_dir: Path | None = None) -> None:
        super().__init__()
        self.data_dir = Path(data_dir) if data_dir else Path.home() / ".dicomtk"
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.db = Database(self.data_dir / "dicomtk.db")
        self.inputs: list[Path] = []
        self.stage: Path | None = None
        self.summary = None            # ImportSummary
        self.records: list[dict] = []  # compact per-file records of readable DICOM files
        self.errors: list[tuple[Path, str]] = []
        self.totals: dict = {}
        self._temp_dirs: list[Path] = []

    # ---- dataset ---------------------------------------------------------------------
    @property
    def candidate_paths(self) -> list[Path]:
        return list(self.summary.candidate_paths) if self.summary else []

    def set_dataset(self, inputs, stage: Path, summary, records, errors) -> None:
        if self.stage and self.stage != stage:
            shutil.rmtree(self.stage, ignore_errors=True)
        self.inputs, self.stage, self.summary = list(inputs), stage, summary
        self.records, self.errors = list(records), list(errors)
        self.totals = profile(build_frame(self.records))["totals"] if self.records else {"files": 0}
        recent = [str(p) for p in self.inputs] + [
            r for r in self.get_setting("recent_inputs", []) if r not in {str(p) for p in self.inputs}
        ]
        self.set_setting("recent_inputs", recent[:8])
        self.changed.emit()

    # ---- settings and jobs -----------------------------------------------------------
    def get_setting(self, key: str, default=None):
        return self.db.get_setting(key, default)

    def set_setting(self, key: str, value) -> None:
        self.db.set_setting(key, value)

    def log_job(self, kind: str, status: str, error: str | None = None) -> None:
        job_id = self.db.add_job(kind, {})
        self.db.update_job(job_id, status=status, progress=1.0 if status == "done" else 0.0, error=error)
        self.jobs_changed.emit()

    # ---- temp files ------------------------------------------------------------------
    def make_temp_dir(self, prefix: str) -> Path:
        path = Path(tempfile.mkdtemp(prefix=prefix))
        self._temp_dirs.append(path)
        return path

    def cleanup(self) -> None:
        for d in self._temp_dirs + ([self.stage] if self.stage else []):
            shutil.rmtree(d, ignore_errors=True)
        self._temp_dirs.clear()
