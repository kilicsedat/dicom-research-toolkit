"""Main window and entry point: `dicomtk-gui` or `python -m dicomtk.ui`."""
from __future__ import annotations

import sys

from PySide6.QtWidgets import (
    QApplication, QHBoxLayout, QListWidget, QMainWindow, QStackedWidget, QWidget,
)

from .pages.anonymizer import AnonymizerPage
from .pages.converter import ConverterPage
from .pages.dashboard import DashboardPage
from .pages.duplicates import DuplicatesPage
from .pages.import_page import ImportPage
from .pages.inspector import InspectorPage
from .pages.profiler import ProfilerPage
from .pages.settings import SettingsPage
from .pages.validator import ValidatorPage
from .pages.viewer import ViewerPage
from .state import AppState
from .theme import stylesheet


class MainWindow(QMainWindow):
    def __init__(self, state: AppState, app: QApplication) -> None:
        super().__init__()
        self.state = state
        self.app = app
        self.setWindowTitle("DICOM Research Toolkit")
        self.resize(1320, 840)

        self.sidebar = QListWidget()
        self.sidebar.setObjectName("sidebar")
        self.sidebar.setFixedWidth(210)
        self.stack = QStackedWidget()
        self._index: dict[str, int] = {}

        self.import_page = ImportPage(state)
        pages: list[tuple[str, QWidget]] = [
            ("Dashboard", DashboardPage(state, self.goto, self._load_recent)),
            ("Import Dataset", self.import_page),
            ("Metadata Inspector", InspectorPage(state)),
            ("Image Viewer", ViewerPage(state)),
            ("Anonymizer", AnonymizerPage(state)),
            ("Dataset Profiler", ProfilerPage(state)),
            ("Format Converter", ConverterPage(state)),
            ("Validator", ValidatorPage(state)),
            ("Duplicate Detector", DuplicatesPage(state)),
            ("Settings", SettingsPage(state, self.apply_theme)),
        ]
        for name, page in pages:
            self._index[name] = self.stack.addWidget(page)
            self.sidebar.addItem(name)
        self.sidebar.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.sidebar.setCurrentRow(0)

        root = QWidget()
        lay = QHBoxLayout(root)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self.sidebar)
        lay.addWidget(self.stack, 1)
        self.setCentralWidget(root)
        self.statusBar().showMessage("Local processing only: no network, no telemetry")
        self.apply_theme(state.get_setting("theme", "light") == "dark")

    def goto(self, name: str) -> None:
        self.sidebar.setCurrentRow(self._index[name])

    def _load_recent(self, path: str) -> None:
        self.import_page.add_input(path)
        self.goto("Import Dataset")

    def apply_theme(self, dark: bool) -> None:
        self.app.setStyleSheet(stylesheet(dark))

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        self.state.cleanup()
        super().closeEvent(event)


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("DICOM Research Toolkit")
    state = AppState()
    window = MainWindow(state, app)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
