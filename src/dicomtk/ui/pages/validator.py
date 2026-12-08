"""Validator page."""
from __future__ import annotations

from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QMessageBox, QPushButton, QVBoxLayout, QWidget

from ...validation.validator import validate_paths
from ..widgets import TablePanel, TaskBar, heading


class ValidatorPage(QWidget):
    def __init__(self, state) -> None:
        super().__init__()
        self.state = state
        self._findings: list[dict] = []
        self.run_btn = QPushButton("Run validation")
        self.run_btn.setObjectName("primary")
        self.run_btn.clicked.connect(self._run)
        self.severity = QComboBox()
        self.severity.addItems(["all", "critical", "warning", "info"])
        self.severity.currentTextChanged.connect(self._show)
        self.summary = QLabel("")
        self.summary.setObjectName("muted")
        self.taskbar = TaskBar(state)
        self.taskbar.busy_changed.connect(lambda busy: self.run_btn.setEnabled(not busy))
        self.table = TablePanel()

        top = QHBoxLayout()
        top.addWidget(QLabel("Show severity"))
        top.addWidget(self.severity)
        top.addStretch(1)
        top.addWidget(self.run_btn)
        lay = QVBoxLayout(self)
        lay.addWidget(heading("Validator",
                              "Findings are labelled 'conformance' (departs from the DICOM standard) or "
                              "'quality' (readable, but may matter for research use). A readable file is not called corrupted."))
        lay.addLayout(top)
        lay.addWidget(self.taskbar)
        lay.addWidget(self.summary)
        lay.addWidget(self.table, 1)

    def _run(self) -> None:
        paths = self.state.candidate_paths
        if not paths:
            QMessageBox.information(self, "Validate", "Import a dataset first.")
            return

        def job(cancel, progress):
            findings, _ = validate_paths(paths, cancel, progress)
            return [f.as_dict() for f in findings]

        self.taskbar.run("validate", job, self._done)

    def _done(self, findings: list[dict]) -> None:
        self._findings = findings
        counts = {s: sum(f["severity"] == s for f in findings) for s in ("critical", "warning", "info")}
        self.summary.setText(f"Critical: {counts['critical']}   Warning: {counts['warning']}   Info: {counts['info']}")
        self._show()

    def _show(self) -> None:
        sev = self.severity.currentText()
        rows = [f for f in self._findings if sev == "all" or f["severity"] == sev]
        self.table.set_rows(rows, ["severity", "category", "code", "message", "path"])
