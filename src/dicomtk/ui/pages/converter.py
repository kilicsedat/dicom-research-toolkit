"""Format Converter page (PNG / JPEG / TIFF)."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
    QMessageBox, QPushButton, QVBoxLayout, QWidget,
)

from ...conversion.images import convert_file
from ...reporting.export import write_table
from ..widgets import TablePanel, TaskBar, ask_folder, heading, warning_label


class ConverterPage(QWidget):
    def __init__(self, state) -> None:
        super().__init__()
        self.state = state
        self.out = QLineEdit()
        browse = QPushButton("Browse…")
        browse.clicked.connect(lambda: self.out.setText(ask_folder(self, "Output folder") or self.out.text()))
        self.format = QComboBox()
        self.format.addItems(["png", "tiff", "jpeg"])
        self.mode = QComboBox()
        self.mode.addItems(["display", "raw"])
        self.custom_window = QCheckBox("Custom window")
        self.center = QDoubleSpinBox()
        self.center.setRange(-100000, 100000)
        self.center.setValue(40)
        self.width = QDoubleSpinBox()
        self.width.setRange(1, 200000)
        self.width.setValue(400)
        self.run_btn = QPushButton("Convert")
        self.run_btn.setObjectName("primary")
        self.run_btn.clicked.connect(self._run)

        out_row = QHBoxLayout()
        out_row.addWidget(self.out, 1)
        out_row.addWidget(browse)
        win_row = QHBoxLayout()
        for w in (self.custom_window, QLabel("Center"), self.center, QLabel("Width"), self.width):
            win_row.addWidget(w)
        win_row.addStretch(1)
        form = QFormLayout()
        form.addRow("Output folder", out_row)
        form.addRow("Format", self.format)
        form.addRow("Mode", self.mode)
        form.addRow("Window (display mode)", win_row)

        self.taskbar = TaskBar(state)
        self.taskbar.busy_changed.connect(lambda busy: self.run_btn.setEnabled(not busy))
        self.table = TablePanel()
        self.summary = QLabel("")
        self.summary.setObjectName("muted")

        lay = QVBoxLayout(self)
        lay.addWidget(heading("Format converter"))
        lay.addWidget(warning_label(
            "display: 8-bit, windowed, display-ready (information is reduced by design).\n"
            "raw: stored pixel values kept as-is (grayscale, PNG/TIFF only); rescale slope/intercept "
            "are NOT applied and are saved in a .raw.json file next to the image."))
        lay.addLayout(form)
        lay.addWidget(self.run_btn)
        lay.addWidget(self.taskbar)
        lay.addWidget(self.summary)
        lay.addWidget(self.table, 1)

    def _run(self) -> None:
        paths = [Path(r["path"]) for r in self.state.records]
        out = self.out.text().strip()
        if not paths:
            QMessageBox.information(self, "Convert", "Import a dataset first.")
            return
        if not out:
            QMessageBox.information(self, "Convert", "Choose an output folder first.")
            return
        fmt, mode = self.format.currentText(), self.mode.currentText()
        window = (self.center.value(), self.width.value()) if self.custom_window.isChecked() else None

        def job(cancel, progress):
            results = []
            for i, p in enumerate(paths, 1):
                if cancel.is_set():
                    break
                results.append(convert_file(p, Path(out), fmt, mode, window))
                progress(i, len(paths))
            rows = [{"source": r.source, "status": r.status, "message": r.message,
                     "outputs": len(r.outputs), "warnings": "; ".join(r.warnings)} for r in results]
            write_table(rows, Path(out) / "conversion_summary.csv")
            return rows

        self.taskbar.run("convert", job, self._done)

    def _done(self, rows: list[dict]) -> None:
        errors = sum(r["status"] == "error" for r in rows)
        self.summary.setText(f"Converted {len(rows) - errors} file(s); {errors} error(s). "
                             "conversion_summary.csv was saved in the output folder.")
        self.table.set_rows(rows, ["source", "status", "message", "outputs", "warnings"])
