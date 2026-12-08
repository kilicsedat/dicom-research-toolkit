"""Import Dataset: choose folders/files/ZIPs, scan in the background, show what was found."""
from __future__ import annotations

import tempfile
from pathlib import Path

from PySide6.QtWidgets import (
    QFileDialog, QHBoxLayout, QListWidget, QMessageBox, QPushButton, QVBoxLayout, QWidget,
)

from ...core.importer import import_paths
from ...dicom.index import collect_records
from ..widgets import TablePanel, TaskBar, heading


class ImportPage(QWidget):
    def __init__(self, state) -> None:
        super().__init__()
        self.state = state
        self.inputs: list[str] = []

        self.list = QListWidget()
        self.list.setMaximumHeight(110)
        add_folder = QPushButton("Add folder…")
        add_files = QPushButton("Add files…")
        add_zip = QPushButton("Add ZIP archive…")
        remove = QPushButton("Remove selected")
        clear = QPushButton("Clear")
        self.scan_btn = QPushButton("Scan dataset")
        self.scan_btn.setObjectName("primary")
        add_folder.clicked.connect(self._add_folder)
        add_files.clicked.connect(self._add_files)
        add_zip.clicked.connect(self._add_zip)
        remove.clicked.connect(self._remove)
        clear.clicked.connect(self._clear)
        self.scan_btn.clicked.connect(self._scan)

        buttons = QHBoxLayout()
        for b in (add_folder, add_files, add_zip, remove, clear):
            buttons.addWidget(b)
        buttons.addStretch(1)
        buttons.addWidget(self.scan_btn)

        self.taskbar = TaskBar(state)
        self.taskbar.busy_changed.connect(lambda busy: self.scan_btn.setEnabled(not busy))
        self.summary = TablePanel()
        self.problems = TablePanel()

        lay = QVBoxLayout(self)
        lay.addWidget(heading("Import dataset",
                              "Source files are only read, never modified. ZIP contents are extracted to a "
                              "temporary folder that is deleted when you close the app."))
        lay.addWidget(self.list)
        lay.addLayout(buttons)
        lay.addWidget(self.taskbar)
        lay.addWidget(self.summary, 1)
        lay.addWidget(heading("Problems and skipped items"))
        lay.addWidget(self.problems, 1)
        state.changed.connect(self._show_summary)
        self._show_summary()

    def add_input(self, path: str) -> None:
        if path and path not in self.inputs:
            self.inputs.append(path)
            self.list.addItem(path)

    def _add_folder(self) -> None:
        self.add_input(QFileDialog.getExistingDirectory(self, "Choose a DICOM folder"))

    def _add_files(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(self, "Choose DICOM files")
        for f in files:
            self.add_input(f)

    def _add_zip(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Choose a ZIP archive", "", "ZIP archives (*.zip)")
        self.add_input(path)

    def _remove(self) -> None:
        for item in self.list.selectedItems():
            self.inputs.remove(item.text())
            self.list.takeItem(self.list.row(item))

    def _clear(self) -> None:
        self.inputs.clear()
        self.list.clear()

    def _scan(self) -> None:
        if not self.inputs:
            QMessageBox.information(self, "Import", "Add at least one folder, file or ZIP first.")
            return
        inputs = [Path(p) for p in self.inputs]

        def job(cancel, progress):
            stage = Path(tempfile.mkdtemp(prefix="dicomtk_stage_"))
            summary = import_paths(inputs, stage, cancel, progress)
            records, errors = collect_records(summary.candidate_paths, cancel, progress)
            return inputs, stage, summary, records, errors

        self.taskbar.run("import", job, lambda res: self.state.set_dataset(*res))

    def _show_summary(self) -> None:
        s = self.state.summary
        if s is None:
            self.summary.set_rows([])
            self.problems.set_rows([])
            return
        t = self.state.totals
        rows = [
            ("Total files discovered", s.discovered),
            ("Readable DICOM files", t.get("files", 0)),
            ("Not DICOM (other files)", s.not_dicom),
            ("Looked like DICOM but could not be read", len(self.state.errors)),
            ("Could not be opened", s.unreadable),
            ("Repeated paths skipped", s.skipped_duplicates),
            ("Patients", t.get("patients", 0)),
            ("Studies", t.get("studies", 0)),
            ("Series", t.get("series", 0)),
            ("Images (frames counted)", t.get("images_incl_frames", 0)),
            ("Compressed / unusual transfer syntax files", t.get("compressed_or_unusual_transfer_syntax", 0)),
            ("Total size (MB)", round(s.total_bytes / 1e6, 2)),
            ("Scan cancelled", "yes (partial)" if s.cancelled else "no"),
        ]
        self.summary.set_rows([{"Item": k, "Value": v} for k, v in rows])
        problems = [{"File": str(p), "Reason": why} for p, why in s.problems]
        problems += [{"File": str(p), "Reason": why} for p, why in self.state.errors]
        self.problems.set_rows(problems, ["File", "Reason"])
