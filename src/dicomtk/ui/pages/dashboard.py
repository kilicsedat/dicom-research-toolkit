"""Dashboard: current dataset totals, recent datasets, job history, quick actions."""
from __future__ import annotations

import time
from typing import Callable

from PySide6.QtWidgets import (
    QGridLayout, QHBoxLayout, QLabel, QListWidget, QPushButton, QVBoxLayout, QWidget,
)

from ..widgets import TablePanel, card, heading


class DashboardPage(QWidget):
    def __init__(self, state, goto: Callable[[str], None], load_recent: Callable[[str], None]) -> None:
        super().__init__()
        self.state = state
        self._load_recent = load_recent
        self.numbers: dict[str, QLabel] = {}

        grid = QGridLayout()
        for col, (key, title) in enumerate((
            ("files", "Files in current dataset"), ("patients", "Patients"), ("studies", "Studies"),
            ("failed", "Failed jobs (history)"),
        )):
            frame = card()
            box = QVBoxLayout(frame)
            num = QLabel("0")
            num.setObjectName("bignum")
            cap = QLabel(title)
            cap.setObjectName("muted")
            box.addWidget(num)
            box.addWidget(cap)
            self.numbers[key] = num
            grid.addWidget(frame, 0, col)

        actions = QHBoxLayout()
        for label, page in (("Import dataset", "Import Dataset"), ("Profile dataset", "Dataset Profiler"),
                            ("Anonymize a copy", "Anonymizer"), ("Validate", "Validator")):
            b = QPushButton(label)
            b.clicked.connect(lambda _=False, p=page: goto(p))
            actions.addWidget(b)
        actions.addStretch(1)

        self.recent = QListWidget()
        self.recent.setMaximumHeight(130)
        self.recent.itemDoubleClicked.connect(lambda item: self._load_recent(item.text()))
        self.jobs = TablePanel(exportable=True)

        lay = QVBoxLayout(self)
        lay.addWidget(heading("Dashboard", "Everything runs locally. Nothing is uploaded and there is no telemetry."))
        lay.addLayout(grid)
        lay.addLayout(actions)
        lay.addWidget(heading("Recent datasets", "Double-click to add one to the Import page (then press Scan)."))
        lay.addWidget(self.recent)
        lay.addWidget(heading("Recent jobs"))
        lay.addWidget(self.jobs, 1)
        state.changed.connect(self.refresh)
        state.jobs_changed.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        t = self.state.totals
        jobs = self.state.db.list_jobs()
        self.numbers["files"].setText(str(t.get("files", 0)))
        self.numbers["patients"].setText(str(t.get("patients", 0)))
        self.numbers["studies"].setText(str(t.get("studies", 0)))
        self.numbers["failed"].setText(str(sum(j["status"] == "failed" for j in jobs)))
        self.recent.clear()
        self.recent.addItems(self.state.get_setting("recent_inputs", []))
        rows = [{"id": j["id"], "job": j["kind"], "status": j["status"],
                 "when": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(j["updated_at"])),
                 "error": j["error"] or ""} for j in jobs[:50]]
        self.jobs.set_rows(rows, ["id", "job", "status", "when", "error"])
