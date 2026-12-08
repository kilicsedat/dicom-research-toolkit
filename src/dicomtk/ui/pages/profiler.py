"""Dataset Profiler: filters, totals, charts, exports."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QComboBox, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QScrollArea,
    QTabWidget, QVBoxLayout, QWidget,
)

from ...profiling.profiler import apply_filters, build_frame, profile, render_charts
from ...reporting.export import write_json, write_table
from ..widgets import TablePanel, TaskBar, ask_save_path, heading

_ALL = "(all)"


class ProfilerPage(QWidget):
    def __init__(self, state) -> None:
        super().__init__()
        self.state = state
        self._df = None
        self._stats: dict = {}

        self.modality = QComboBox()
        self.manufacturer = QComboBox()
        self.date_from = QLineEdit()
        self.date_from.setPlaceholderText("From YYYYMMDD")
        self.date_to = QLineEdit()
        self.date_to.setPlaceholderText("To YYYYMMDD")
        self.run_btn = QPushButton("Compute profile")
        self.run_btn.setObjectName("primary")
        self.run_btn.clicked.connect(self._run)
        export_stats = QPushButton("Export statistics (JSON)…")
        export_rows = QPushButton("Export file table…")
        export_stats.clicked.connect(self._export_stats)
        export_rows.clicked.connect(self._export_rows)

        filters = QHBoxLayout()
        for label, w in (("Modality", self.modality), ("Manufacturer", self.manufacturer)):
            filters.addWidget(QLabel(label))
            filters.addWidget(w)
        filters.addWidget(self.date_from)
        filters.addWidget(self.date_to)
        filters.addStretch(1)
        filters.addWidget(self.run_btn)
        filters.addWidget(export_stats)
        filters.addWidget(export_rows)

        self.taskbar = TaskBar(state)
        self.taskbar.busy_changed.connect(lambda busy: self.run_btn.setEnabled(not busy))
        self.totals = TablePanel(exportable=False)
        self.tabs = QTabWidget()
        self.tabs.addTab(self.totals, "Totals and distributions")

        lay = QVBoxLayout(self)
        lay.addWidget(heading("Dataset profiler",
                              "Statistics are computed from compact per-file records; pixel data is not loaded."))
        lay.addLayout(filters)
        lay.addWidget(self.taskbar)
        lay.addWidget(self.tabs, 1)
        state.changed.connect(self._refresh_filters)
        self._refresh_filters()

    def _refresh_filters(self) -> None:
        for combo, key in ((self.modality, "modality"), (self.manufacturer, "manufacturer")):
            combo.clear()
            combo.addItem(_ALL)
            for v in sorted({r[key] for r in self.state.records if r[key]}):
                combo.addItem(v)

    def _run(self) -> None:
        if not self.state.records:
            QMessageBox.information(self, "Profile", "Import a dataset first.")
            return
        records = list(self.state.records)
        mod = None if self.modality.currentText() == _ALL else self.modality.currentText()
        man = None if self.manufacturer.currentText() == _ALL else self.manufacturer.currentText()
        d_from, d_to = self.date_from.text().strip() or None, self.date_to.text().strip() or None
        chart_dir = self.state.make_temp_dir("dicomtk_charts_")

        def job(cancel, progress):
            df = apply_filters(build_frame(records), mod, man, d_from, d_to)
            stats = profile(df)
            charts = render_charts(df, chart_dir)
            return df, stats, charts

        self.taskbar.run("profile", job, self._done)

    def _done(self, result) -> None:
        self._df, self._stats, charts = result
        rows = []
        for section, data in self._stats.items():
            if isinstance(data, dict):
                for k, v in data.items():
                    rows.append({"Section": section, "Item": str(k), "Value": v})
        self.totals.set_rows(rows, ["Section", "Item", "Value"])
        while self.tabs.count() > 1:
            self.tabs.removeTab(1)
        for path in charts:
            label = QLabel()
            label.setPixmap(QPixmap(str(path)).scaledToWidth(760))
            scroll = QScrollArea()
            scroll.setWidget(label)
            self.tabs.addTab(scroll, Path(path).stem.replace("_", " "))

    def _export_stats(self) -> None:
        if not self._stats:
            QMessageBox.information(self, "Export", "Compute a profile first.")
            return
        path = ask_save_path(self, "Export statistics", ".json")
        if path:
            try:
                write_json(self._stats, path.with_suffix(".json"))
            except Exception as exc:  # noqa: BLE001
                QMessageBox.critical(self, "Export failed", f"{type(exc).__name__}: {exc}")

    def _export_rows(self) -> None:
        if self._df is None:
            QMessageBox.information(self, "Export", "Compute a profile first.")
            return
        path = ask_save_path(self, "Export file table")
        if path:
            try:
                write_table(self._df, path)
            except Exception as exc:  # noqa: BLE001
                QMessageBox.critical(self, "Export failed", f"{type(exc).__name__}: {exc}")
