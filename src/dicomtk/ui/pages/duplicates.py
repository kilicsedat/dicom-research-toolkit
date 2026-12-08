"""Duplicate Detector page. Reports candidates only; never deletes or moves files."""
from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QLabel, QMessageBox, QPushButton, QVBoxLayout, QWidget

from ...duplicate_detection.detect import duplicate_report
from ..widgets import TablePanel, TaskBar, heading, warning_label


class DuplicatesPage(QWidget):
    def __init__(self, state) -> None:
        super().__init__()
        self.state = state
        self.run_btn = QPushButton("Find duplicate candidates")
        self.run_btn.setObjectName("primary")
        self.run_btn.clicked.connect(self._run)
        self.summary = QLabel("")
        self.summary.setObjectName("muted")
        self.taskbar = TaskBar(state)
        self.taskbar.busy_changed.connect(lambda busy: self.run_btn.setEnabled(not busy))
        self.table = TablePanel()

        top = QHBoxLayout()
        top.addStretch(1)
        top.addWidget(self.run_btn)
        lay = QVBoxLayout(self)
        lay.addWidget(heading("Duplicate detector"))
        lay.addWidget(warning_label(
            "Candidates only. This tool never deletes or moves files. 'metadata_match' groups can be "
            "legitimate repeated acquisitions; 'identical_pixels' groups can be re-anonymised copies. "
            "Inspect each group before deciding what to keep."))
        lay.addLayout(top)
        lay.addWidget(self.taskbar)
        lay.addWidget(self.summary)
        lay.addWidget(self.table, 1)

    def _run(self) -> None:
        records = list(self.state.records)
        if not records:
            QMessageBox.information(self, "Duplicates", "Import a dataset first.")
            return
        self.taskbar.run("find duplicates", lambda cancel, progress: duplicate_report(records), self._done)

    def _done(self, rows: list[dict]) -> None:
        groups = len({r["group_id"] for r in rows})
        self.summary.setText(f"{groups} candidate group(s), {len(rows)} file(s) listed")
        self.table.set_rows(rows, ["group_id", "kind", "path", "note"])
