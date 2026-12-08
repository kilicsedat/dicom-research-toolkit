"""Metadata Inspector: file list on the left, searchable tag tree on the right."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMessageBox, QPushButton, QSplitter, QTreeWidget, QTreeWidgetItem,
    QVBoxLayout, QWidget,
)

from ...dicom.reader import ReadError, read_dicom, transfer_syntax
from ...metadata.extract import KEY_KEYWORDS, SENSITIVE_KEYWORDS, flatten
from ...reporting.export import write_table
from ..widgets import TablePanel, TaskBar, ask_save_path, heading

_FILE_COLUMNS = ["file", "modality", "study_date", "series_uid", "rows", "columns", "transfer_syntax"]


class TagPicker(QDialog):
    def __init__(self, parent) -> None:
        super().__init__(parent)
        self.setWindowTitle("Choose tags to export")
        self.list = QListWidget()
        for kw in KEY_KEYWORDS + ["TransferSyntaxUID"]:
            label = f"{kw}  (sensitive)" if kw in SENSITIVE_KEYWORDS else kw
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, kw)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Unchecked if kw in SENSITIVE_KEYWORDS else Qt.CheckState.Checked)
            self.list.addItem(item)
        self.extra = QLineEdit()
        self.extra.setPlaceholderText("Extra DICOM keywords, comma separated (e.g. KVP, SeriesNumber)")
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Sensitive tags are unchecked by default. Exported files can contain identifiers."))
        lay.addWidget(self.list)
        lay.addWidget(self.extra)
        lay.addWidget(buttons)
        self.resize(460, 560)

    def selected(self) -> list[str]:
        out = [self.list.item(i).data(Qt.ItemDataRole.UserRole)
               for i in range(self.list.count()) if self.list.item(i).checkState() == Qt.CheckState.Checked]
        out += [k.strip() for k in self.extra.text().split(",") if k.strip()]
        return out


class InspectorPage(QWidget):
    def __init__(self, state) -> None:
        super().__init__()
        self.state = state
        self._rows = []

        self.files = TablePanel(exportable=False)
        self.files.rowSelected.connect(self._load_file)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Search tag name, number (0010,0010) or value…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._apply_filter)
        self.mask = QCheckBox("Mask sensitive values")
        self.mask.setChecked(True)
        self.mask.toggled.connect(self._rebuild)
        expand = QPushButton("Expand all")
        collapse = QPushButton("Collapse all")
        export_one = QPushButton("Export this file…")
        export_all = QPushButton("Export tags for all files…")
        expand.clicked.connect(lambda: self.tree.expandAll())
        collapse.clicked.connect(lambda: self.tree.collapseAll())
        export_one.clicked.connect(self._export_one)
        export_all.clicked.connect(self._export_all)

        self.tree = QTreeWidget()
        self.tree.setColumnCount(4)
        self.tree.setHeaderLabels(["Tag", "Name", "VR", "Value"])
        self.tree.setColumnWidth(0, 130)
        self.tree.setColumnWidth(1, 230)
        self.tree.setColumnWidth(2, 50)
        self.tree.setAlternatingRowColors(True)
        self.legend = QLabel("Orange rows are potentially identifying (sensitive) elements.")
        self.legend.setObjectName("muted")

        top = QHBoxLayout()
        top.addWidget(self.search, 1)
        top.addWidget(self.mask)
        top.addWidget(expand)
        top.addWidget(collapse)
        top.addWidget(export_one)
        top.addWidget(export_all)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.addLayout(top)
        rl.addWidget(self.tree, 1)
        rl.addWidget(self.legend)

        split = QSplitter()
        split.addWidget(self.files)
        split.addWidget(right)
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 2)

        self.taskbar = TaskBar(state)
        lay = QVBoxLayout(self)
        lay.addWidget(heading("Metadata inspector", "Select a file to browse its tags, including nested sequences."))
        lay.addWidget(split, 1)
        lay.addWidget(self.taskbar)
        state.changed.connect(self._refresh)
        self._refresh()

    def _refresh(self) -> None:
        rows = [{"file": Path(r["path"]).name, "modality": r["modality"], "study_date": r["study_date"],
                 "series_uid": r["series_uid"], "rows": r["rows"], "columns": r["columns"],
                 "transfer_syntax": r["transfer_syntax"], "_path": r["path"]} for r in self.state.records]
        self._paths = {r["file"] + r["series_uid"] + str(i): r["_path"] for i, r in enumerate(rows)}
        self.files.set_rows(rows, _FILE_COLUMNS)
        self._rows = []
        self.tree.clear()

    def _load_file(self, row: dict) -> None:
        try:
            ds = read_dicom(Path(row["_path"]), "skip")
        except ReadError as exc:
            QMessageBox.warning(self, "Cannot read file", exc.reason)
            return
        self._rows = flatten(ds)
        self._rebuild()

    def _rebuild(self) -> None:
        self.tree.clear()
        parents: dict[int, QTreeWidgetItem] = {}
        orange = QBrush(QColor("#c77700"))
        for r in self._rows:
            value = "<hidden>" if (self.mask.isChecked() and r.sensitive) else r.value
            parent = parents.get(r.depth - 1) if r.depth > 0 else None
            item = QTreeWidgetItem(parent or self.tree.invisibleRootItem(), [r.tag, r.keyword, r.vr, value])
            if r.sensitive:
                for c in range(4):
                    item.setForeground(c, orange)
            parents[r.depth] = item
        self.tree.expandToDepth(0)
        self._apply_filter()

    def _apply_filter(self) -> None:
        q = self.search.text().strip().lower()

        def visit(item: QTreeWidgetItem) -> bool:
            own = (not q) or any(q in item.text(c).lower() for c in range(4))
            hit = False
            for i in range(item.childCount()):
                if visit(item.child(i)):
                    hit = True
            show = own or hit
            item.setHidden(not show)
            if q and hit:
                item.setExpanded(True)
            return show

        root = self.tree.invisibleRootItem()
        for i in range(root.childCount()):
            visit(root.child(i))

    def _export_one(self) -> None:
        if not self._rows:
            QMessageBox.information(self, "Export", "Select a file first.")
            return
        path = ask_save_path(self, "Export this file's metadata")
        if not path:
            return
        mask = self.mask.isChecked()
        rows = [{"tag": r.tag, "name": r.keyword, "vr": r.vr, "depth": r.depth,
                 "value": "<hidden>" if (mask and r.sensitive) else r.value, "sensitive": r.sensitive}
                for r in self._rows]
        try:
            write_table(rows, path)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Export failed", f"{type(exc).__name__}: {exc}")

    def _export_all(self) -> None:
        paths = [Path(r["path"]) for r in self.state.records]
        if not paths:
            QMessageBox.information(self, "Export", "Import a dataset first.")
            return
        dlg = TagPicker(self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        tags = dlg.selected()
        out = ask_save_path(self, "Export tags for all files")
        if not tags or not out:
            return

        def job(cancel, progress):
            rows = []
            for i, p in enumerate(paths, 1):
                if cancel.is_set():
                    break
                row = {"path": str(p)}
                try:
                    ds = read_dicom(p, "skip")
                    for kw in tags:
                        v = transfer_syntax(ds) if kw == "TransferSyntaxUID" else ds.get(kw)
                        row[kw] = "" if v is None else str(v)
                except ReadError as exc:
                    row["error"] = exc.reason
                rows.append(row)
                progress(i, len(paths))
            write_table(rows, out)
            return len(rows)

        self.taskbar.run("export metadata", job,
                         lambda n: QMessageBox.information(self, "Export", f"Wrote {n} row(s) to {out.name}"))
