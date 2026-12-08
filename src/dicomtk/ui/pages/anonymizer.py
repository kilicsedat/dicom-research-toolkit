"""Anonymizer page: configure a profile, preview, then write anonymized COPIES."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
    QMessageBox, QPushButton, QSpinBox, QVBoxLayout, QWidget,
)

from ...anonymization.engine import Anonymizer
from ...anonymization.flags import burned_in_risks
from ...anonymization.profile import AnonymizationProfile
from ...anonymization.runner import RunResult, anonymize_paths
from ...cli import _load_secret
from ...dicom.reader import ReadError, read_dicom
from ...reporting.export import write_table
from ..widgets import TablePanel, TaskBar, ask_folder, heading, warning_label

LIMITS = (
    "Metadata de-identification alone does NOT guarantee removal of all identifying information. "
    "Burned-in text in pixels, overlays, structured reports and free-text fields may remain. "
    "This tool flags such files for review; it does not detect or remove burned-in text, and its default "
    "rules are a PS3.15-informed subset, not a certified profile. Originals are never modified."
)


class AnonymizerPage(QWidget):
    def __init__(self, state) -> None:
        super().__init__()
        self.state = state
        self.out = QLineEdit()
        self.report_dir = QLineEdit()
        self.secret_path = QLineEdit(str(state.data_dir / "anonymization_secret.txt"))
        self.private = QComboBox()
        self.private.addItems(["remove", "keep"])
        self.dates = QComboBox()
        self.dates.addItems(["shift", "remove", "keep"])
        self.free_text = QComboBox()
        self.free_text.addItems(["flag", "keep", "remove"])
        self.max_shift = QSpinBox()
        self.max_shift.setRange(1, 3650)
        self.max_shift.setValue(365)
        self.write_key = QCheckBox("Also write a key file linking real patient IDs to pseudonyms (highly sensitive)")
        self.key_path = QLineEdit()
        self.key_path.setPlaceholderText("Key file path (CSV) — store separately from the data")

        def row(edit: QLineEdit, folder: bool = True) -> QHBoxLayout:
            btn = QPushButton("Browse…")
            if folder:
                btn.clicked.connect(lambda: edit.setText(ask_folder(self, "Choose folder") or edit.text()))
            else:
                btn.clicked.connect(lambda: edit.setText(
                    QFileDialog.getSaveFileName(self, "Choose file", edit.text())[0] or edit.text()))
            lay = QHBoxLayout()
            lay.addWidget(edit, 1)
            lay.addWidget(btn)
            return lay

        form = QFormLayout()
        form.addRow("Output folder (new copies)", row(self.out))
        form.addRow("Report folder (keep outside output)", row(self.report_dir))
        form.addRow("Secret file", row(self.secret_path, folder=False))
        form.addRow("Private tags", self.private)
        form.addRow("Dates", self.dates)
        form.addRow("Free-text descriptions", self.free_text)
        form.addRow("Max date shift (days)", self.max_shift)
        form.addRow(self.write_key)
        form.addRow(self.key_path)

        self.preview_btn = QPushButton("Preview on first file")
        self.run_btn = QPushButton("Create anonymized copies")
        self.run_btn.setObjectName("primary")
        save_prof = QPushButton("Save profile…")
        load_prof = QPushButton("Load profile…")
        self.preview_btn.clicked.connect(self._preview)
        self.run_btn.clicked.connect(self._run)
        save_prof.clicked.connect(self._save_profile)
        load_prof.clicked.connect(self._load_profile)
        buttons = QHBoxLayout()
        for b in (save_prof, load_prof, self.preview_btn):
            buttons.addWidget(b)
        buttons.addStretch(1)
        buttons.addWidget(self.run_btn)

        self.taskbar = TaskBar(state)
        self.taskbar.busy_changed.connect(lambda busy: self.run_btn.setEnabled(not busy))
        self.info = QLabel("")
        self.info.setObjectName("muted")
        self.info.setWordWrap(True)
        self.table = TablePanel()

        lay = QVBoxLayout(self)
        lay.addWidget(heading("Anonymizer"))
        lay.addWidget(warning_label(LIMITS))
        lay.addLayout(form)
        lay.addLayout(buttons)
        lay.addWidget(self.taskbar)
        lay.addWidget(self.info)
        lay.addWidget(self.table, 1)

    # ---- profile -----------------------------------------------------------------------
    def _profile(self, secret: str) -> AnonymizationProfile:
        p = AnonymizationProfile(
            secret=secret, private_tags=self.private.currentText(), date_policy=self.dates.currentText(),
            free_text_policy=self.free_text.currentText(), max_shift_days=self.max_shift.value())
        p.validate()
        return p

    def _secret(self) -> str:
        path = Path(self.secret_path.text().strip())
        existed = path.exists()
        secret = _load_secret(path)
        if not existed:
            QMessageBox.information(
                self, "Secret file created",
                f"A new secret was saved to:\n{path}\n\nKeep it private and backed up. The same secret reproduces "
                "the same pseudonyms, UIDs and date shifts; anyone who holds it can recompute them.")
        return secret

    def _save_profile(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Save profile", "", "JSON (*.json)")
        if path:
            self._profile("x" * 16).to_json(Path(path))  # the secret is never written to profile files

    def _load_profile(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Load profile", "", "JSON (*.json)")
        if not path:
            return
        try:
            p = AnonymizationProfile.from_json(Path(path))
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Cannot load profile", f"{type(exc).__name__}: {exc}")
            return
        self.private.setCurrentText(p.private_tags)
        self.dates.setCurrentText(p.date_policy)
        self.free_text.setCurrentText(p.free_text_policy)
        self.max_shift.setValue(p.max_shift_days)

    # ---- actions -----------------------------------------------------------------------
    def _preview(self) -> None:
        paths = self.state.candidate_paths
        if not paths:
            QMessageBox.information(self, "Preview", "Import a dataset first.")
            return
        try:
            ds = read_dicom(paths[0], "load")
            flags = burned_in_risks(ds)
            audit, pseudo, _ = Anonymizer(self._profile(self._secret())).anonymize_dataset(ds)
        except (ReadError, ValueError) as exc:
            QMessageBox.warning(self, "Preview", str(exc))
            return
        self.table.set_rows([a.__dict__ for a in audit], ["depth", "tag", "keyword", "action"])
        self.info.setText(f"Preview of one file (nothing written). Pseudonymous patient ID: {pseudo}. "
                          + ("Flags: " + "; ".join(flags) if flags else "No burned-in/text flags for this file."))

    def _run(self) -> None:
        paths = self.state.candidate_paths
        out, rep = self.out.text().strip(), self.report_dir.text().strip()
        if not paths:
            QMessageBox.information(self, "Anonymize", "Import a dataset first.")
            return
        if not out or not rep:
            QMessageBox.information(self, "Anonymize", "Choose an output folder and a report folder.")
            return
        if self.write_key.isChecked() and not self.key_path.text().strip():
            QMessageBox.information(self, "Anonymize", "Choose a path for the key file or untick that option.")
            return
        answer = QMessageBox.question(
            self, "Create anonymized copies",
            f"Write anonymized copies of {len(paths)} file(s) to:\n{out}\n\n{LIMITS}\n\nContinue?")
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            profile = self._profile(self._secret())
        except ValueError as exc:
            QMessageBox.warning(self, "Anonymize", str(exc))
            return
        roots = list(self.state.inputs)

        def job(cancel, progress):
            return anonymize_paths(paths, Path(out), profile, roots, cancel, progress)

        self.taskbar.run("anonymize", job, self._done)

    def _done(self, result: RunResult) -> None:
        rep = Path(self.report_dir.text().strip())
        try:
            write_table([o.__dict__ for o in result.outcomes], rep / "outcomes.csv")
            write_table(result.audit_rows, rep / "audit.csv")
            if self.write_key.isChecked():
                write_table([{"original_patient_id": k, "pseudonym": v} for k, v in result.key_map.items()],
                            Path(self.key_path.text().strip()))
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Report failed", f"{type(exc).__name__}: {exc}")
        flagged = sum(bool(o.burned_in_reasons) for o in result.outcomes)
        self.info.setText(
            f"Written: {result.ok_count}   Errors: {result.error_count}   Flagged for burned-in/text review: {flagged}. "
            f"Reports were saved in {rep} (outcomes.csv lists source paths: do not share it with the data).")
        self.table.set_rows([o.__dict__ for o in result.outcomes],
                            ["status", "message", "burned_in_reasons", "source", "output"])
