"""Light and dark neutral themes as Qt style sheets."""
from __future__ import annotations

from string import Template

LIGHT = dict(
    bg="#f4f5f7", surface="#ffffff", text="#1f2933", muted="#566272", accent="#2f6fb0",
    accent_text="#ffffff", border="#d5dae1", sidebar="#1d2733", sidebar_text="#d3dae3",
    sidebar_sel="#2f6fb0", warn_bg="#fff4e0", warn_text="#6b4200",
)
DARK = dict(
    bg="#14181d", surface="#1c222a", text="#e6e9ed", muted="#9aa6b4", accent="#4f8fd0",
    accent_text="#ffffff", border="#2e3743", sidebar="#0e1217", sidebar_text="#c3ccd7",
    sidebar_sel="#2f6fb0", warn_bg="#3a2c10", warn_text="#f3d79a",
)

_QSS = Template("""
QWidget { background: $bg; color: $text; font-size: 13px; }
QLabel { background: transparent; }
QLabel#h1 { font-size: 22px; font-weight: 600; }
QLabel#muted { color: $muted; }
QLabel#bignum { font-size: 28px; font-weight: 600; }
QLabel#warning { background: $warn_bg; color: $warn_text; border: 1px solid $border;
                 border-radius: 6px; padding: 8px; }
QFrame#card { background: $surface; border: 1px solid $border; border-radius: 8px; }
QListWidget#sidebar { background: $sidebar; color: $sidebar_text; border: none;
                      padding-top: 12px; outline: 0; }
QListWidget#sidebar::item { padding: 10px 18px; }
QListWidget#sidebar::item:selected { background: $sidebar_sel; color: #ffffff; }
QPushButton { background: $surface; border: 1px solid $border; border-radius: 6px;
              padding: 6px 14px; }
QPushButton:hover { border-color: $accent; }
QPushButton:disabled { color: $muted; }
QPushButton#primary { background: $accent; color: $accent_text; border: none; }
QPushButton#primary:disabled { background: $border; color: $muted; }
QToolButton { background: $surface; border: 1px solid $border; border-radius: 6px; padding: 5px 10px; }
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QTextEdit {
    background: $surface; border: 1px solid $border; border-radius: 6px; padding: 4px 8px; }
QTableView, QTreeWidget, QListWidget { background: $surface; alternate-background-color: $bg;
    border: 1px solid $border; gridline-color: $border; }
QHeaderView::section { background: $bg; color: $muted; border: none;
    border-bottom: 1px solid $border; padding: 6px; }
QProgressBar { border: 1px solid $border; border-radius: 6px; text-align: center;
               background: $surface; }
QProgressBar::chunk { background: $accent; border-radius: 5px; }
QTabWidget::pane { border: 1px solid $border; }
QGroupBox { border: 1px solid $border; border-radius: 8px; margin-top: 12px; padding: 10px; }
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; }
QScrollArea { border: none; }
""")


def stylesheet(dark: bool) -> str:
    return _QSS.substitute(DARK if dark else LIGHT)
