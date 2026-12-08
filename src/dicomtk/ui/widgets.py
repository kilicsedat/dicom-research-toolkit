"""Reusable widgets: table panel, background task bar, headings."""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QSortFilterProxyModel, Qt, QThread, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QAbstractItemView, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QMenu,
    QMessageBox, QProgressBar, QPushButton, QTableView, QToolButton, QVBoxLayout, QWidget,
)

from ..reporting.export import write_table


def _fmt(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value != value:  # NaN
        return ""
    if isinstance(value, (list, tuple)):
        return "; ".join(str(v) for v in value)
    return str(value)


def heading(title: str, subtitle: str = "") -> QWidget:
    box = QWidget()
    lay = QVBoxLayout(box)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(2)
    h = QLabel(title)
    h.setObjectName("h1")
    lay.addWidget(h)
    if subtitle:
        s = QLabel(subtitle)
        s.setObjectName("muted")
        s.setWordWrap(True)
        lay.addWidget(s)
    return box


def warning_label(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setObjectName("warning")
    lab.setWordWrap(True)
    return lab


def card() -> QFrame:
    f = QFrame()
    f.setObjectName("card")
    return f


def ask_save_path(parent, title: str = "Export", default_suffix: str = ".csv") -> Path | None:
    path, _ = QFileDialog.getSaveFileName(parent, title, "", "CSV (*.csv);;Excel (*.xlsx);;JSON (*.json)")
    if not path:
        return None
    p = Path(path)
    return p if p.suffix else p.with_suffix(default_suffix)


def ask_folder(parent, title: str) -> str:
    return QFileDialog.getExistingDirectory(parent, title)


class DictTableModel(QAbstractTableModel):
    def __init__(self) -> None:
        super().__init__()
        self.rows: list[dict] = []
        self.columns: list[str] = []

    def set_rows(self, rows: list[dict], columns: list[str] | None = None) -> None:
        self.beginResetModel()
        self.rows = list(rows)
        self.columns = columns or (list(self.rows[0].keys()) if self.rows else [])
        self.endResetModel()

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.columns)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        value = self.rows[index.row()].get(self.columns[index.column()])
        if role == Qt.ItemDataRole.DisplayRole:
            return _fmt(value)
        if role == Qt.ItemDataRole.UserRole:  # used for sorting
            return value if isinstance(value, (int, float)) and value == value else _fmt(value)
        return None

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole):
        if role == Qt.ItemDataRole.DisplayRole and orientation == Qt.Orientation.Horizontal:
            return self.columns[section]
        return None


class TablePanel(QWidget):
    """Sortable, filterable table with column chooser and export of the visible (filtered) rows."""

    rowSelected = Signal(dict)

    def __init__(self, exportable: bool = True) -> None:
        super().__init__()
        self.model = DictTableModel()
        self.proxy = QSortFilterProxyModel(self)
        self.proxy.setSourceModel(self.model)
        self.proxy.setSortRole(Qt.ItemDataRole.UserRole)
        self.proxy.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.proxy.setFilterKeyColumn(-1)

        self.view = QTableView()
        self.view.setModel(self.proxy)
        self.view.setSortingEnabled(True)
        self.view.setAlternatingRowColors(True)
        self.view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.view.verticalHeader().setVisible(False)
        self.view.horizontalHeader().setStretchLastSection(True)
        self.view.selectionModel().currentRowChanged.connect(self._on_current)

        self.filter_edit = QLineEdit()
        self.filter_edit.setPlaceholderText("Filter rows…")
        self.filter_edit.setClearButtonEnabled(True)
        self.filter_edit.textChanged.connect(self.proxy.setFilterFixedString)
        self.count_label = QLabel("")
        self.count_label.setObjectName("muted")
        self.columns_btn = QToolButton()
        self.columns_btn.setText("Columns")
        self.columns_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.columns_btn.setMenu(QMenu(self.columns_btn))

        bar = QHBoxLayout()
        bar.addWidget(self.filter_edit, 1)
        bar.addWidget(self.columns_btn)
        if exportable:
            export = QPushButton("Export…")
            export.clicked.connect(self._export)
            bar.addWidget(export)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addLayout(bar)
        lay.addWidget(self.view, 1)
        lay.addWidget(self.count_label)
        self.proxy.layoutChanged.connect(self._update_count)
        self.proxy.modelReset.connect(self._update_count)

    def set_rows(self, rows: list[dict], columns: list[str] | None = None) -> None:
        self.model.set_rows(rows, columns)
        menu = self.columns_btn.menu()
        menu.clear()
        for i, name in enumerate(self.model.columns):
            act = QAction(name, menu)
            act.setCheckable(True)
            act.setChecked(True)
            act.toggled.connect(lambda on, c=i: self.view.setColumnHidden(c, not on))
            menu.addAction(act)
        if 0 < len(rows) <= 2000:
            self.view.resizeColumnsToContents()
        self._update_count()

    def visible_rows(self) -> list[dict]:
        return [self.model.rows[self.proxy.mapToSource(self.proxy.index(r, 0)).row()]
                for r in range(self.proxy.rowCount())]

    def _update_count(self) -> None:
        self.count_label.setText(f"{self.proxy.rowCount()} of {len(self.model.rows)} rows")

    def _on_current(self, current: QModelIndex, _previous: QModelIndex) -> None:
        if current.isValid():
            src = self.proxy.mapToSource(current)
            self.rowSelected.emit(self.model.rows[src.row()])

    def _export(self) -> None:
        path = ask_save_path(self, "Export table")
        if not path:
            return
        try:
            write_table(self.visible_rows(), path)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Export failed", f"{type(exc).__name__}: {exc}")
        else:
            QMessageBox.information(self, "Export", f"Saved {path.name}")


class Task(QThread):
    progress = Signal(int, int)
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, fn: Callable, parent=None) -> None:
        super().__init__(parent)
        self._fn = fn
        self.cancel_event = threading.Event()

    def run(self) -> None:
        try:
            result = self._fn(self.cancel_event, lambda done, total: self.progress.emit(done, total))
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(f"{type(exc).__name__}: {exc}")
        else:
            self.succeeded.emit(result)

    def cancel(self) -> None:
        self.cancel_event.set()


class TaskBar(QWidget):
    """Progress bar + status + Cancel. Runs fn(cancel_event, progress_cb) off the UI thread,
    logs the outcome to job history, and never swallows errors."""

    busy_changed = Signal(bool)

    def __init__(self, state) -> None:
        super().__init__()
        self.state = state
        self._task: Task | None = None
        self._kind = ""
        self._on_done: Callable | None = None
        self.bar = QProgressBar()
        self.bar.setRange(0, 1)
        self.bar.setValue(0)
        self.label = QLabel("Idle")
        self.label.setObjectName("muted")
        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.clicked.connect(self._cancel)
        row = QHBoxLayout()
        row.addWidget(self.bar, 1)
        row.addWidget(self.cancel_btn)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addLayout(row)
        lay.addWidget(self.label)

    @property
    def busy(self) -> bool:
        return self._task is not None

    def run(self, kind: str, fn: Callable, on_done: Callable) -> None:
        if self._task is not None:
            return
        self._kind, self._on_done = kind, on_done
        task = Task(fn, self)
        self._task = task
        task.progress.connect(self._on_progress)
        task.succeeded.connect(self._on_success)
        task.failed.connect(self._on_failure)
        task.finished.connect(self._on_finished)
        self.bar.setRange(0, 0)
        self.label.setText(f"{kind}: running…")
        self.cancel_btn.setEnabled(True)
        self.busy_changed.emit(True)
        task.start()

    def _cancel(self) -> None:
        if self._task:
            self._task.cancel()
            self.label.setText(f"{self._kind}: cancelling…")

    def _on_progress(self, done: int, total: int) -> None:
        self.bar.setRange(0, max(total, 1))
        self.bar.setValue(done)
        self.label.setText(f"{self._kind}: {done} / {total}")

    def _on_success(self, result) -> None:
        cancelled = bool(self._task and self._task.cancel_event.is_set())
        self.state.log_job(self._kind, "cancelled" if cancelled else "done")
        self.label.setText(f"{self._kind}: {'cancelled, results are partial' if cancelled else 'finished'}")
        if self.bar.maximum() == 0:
            self.bar.setRange(0, 1)
        if self._on_done:
            self._on_done(result)

    def _on_failure(self, message: str) -> None:
        self.state.log_job(self._kind, "failed", message)
        self.label.setText(f"{self._kind}: failed")
        self.bar.setRange(0, 1)
        self.bar.setValue(0)
        QMessageBox.critical(self, f"{self._kind} failed", message)

    def _on_finished(self) -> None:
        task, self._task = self._task, None
        self.cancel_btn.setEnabled(False)
        self.busy_changed.emit(False)
        if task:
            task.deleteLater()
