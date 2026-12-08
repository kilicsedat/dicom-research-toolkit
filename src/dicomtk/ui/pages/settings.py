"""Settings: theme and information about local data handling."""
from __future__ import annotations

from typing import Callable

from PySide6.QtWidgets import QComboBox, QFormLayout, QLabel, QVBoxLayout, QWidget

from ..widgets import heading


class SettingsPage(QWidget):
    def __init__(self, state, apply_theme: Callable[[bool], None]) -> None:
        super().__init__()
        self.state = state
        self.theme = QComboBox()
        self.theme.addItems(["light", "dark"])
        self.theme.setCurrentText(state.get_setting("theme", "light"))
        self.theme.currentTextChanged.connect(lambda t: (state.set_setting("theme", t), apply_theme(t == "dark")))

        info = QLabel(
            "Privacy: the toolkit's own code makes no network connections and sends no telemetry. "
            "Third-party dependencies have not been audited yet. Running locally does not by itself make a "
            "deployment compliant with HIPAA, GDPR or institutional rules; secure storage, access control and "
            "disk encryption remain your responsibility. Secure deletion of files cannot be guaranteed by this app."
        )
        info.setWordWrap(True)
        info.setObjectName("muted")
        form = QFormLayout()
        form.addRow("Theme", self.theme)
        form.addRow("App data folder", QLabel(str(state.data_dir)))
        lay = QVBoxLayout(self)
        lay.addWidget(heading("Settings"))
        lay.addLayout(form)
        lay.addWidget(info)
        lay.addStretch(1)
