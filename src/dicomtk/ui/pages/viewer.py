"""Image Viewer: pick a file, scroll frames, adjust window/level, zoom."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QComboBox, QDoubleSpinBox, QHBoxLayout, QLabel, QListWidget, QMessageBox, QPushButton,
    QScrollArea, QSlider, QSplitter, QVBoxLayout, QWidget,
)

from ...conversion.preview import LoadedImage, load_image, render
from ..widgets import TaskBar, heading


class ViewerPage(QWidget):
    def __init__(self, state) -> None:
        super().__init__()
        self.state = state
        self._img: LoadedImage | None = None
        self._pixmap: QPixmap | None = None

        self.files = QListWidget()
        self.files.currentRowChanged.connect(self._select)

        self.canvas = QLabel("Select a file")
        self.canvas.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.scroll = QScrollArea()
        self.scroll.setWidget(self.canvas)
        self.scroll.setWidgetResizable(True)

        self.frame_slider = QSlider(Qt.Orientation.Horizontal)
        self.frame_slider.setRange(0, 0)
        self.frame_slider.valueChanged.connect(self._redraw)
        self.frame_label = QLabel("Frame 1 / 1")
        self.center = QDoubleSpinBox()
        self.width = QDoubleSpinBox()
        for sp, lo, hi in ((self.center, -200000, 200000), (self.width, 1, 400000)):
            sp.setRange(lo, hi)
            sp.setDecimals(1)
            sp.setKeyboardTracking(False)
            sp.valueChanged.connect(self._redraw)
        reset = QPushButton("Reset window")
        reset.clicked.connect(self._reset_window)
        self.zoom = QComboBox()
        self.zoom.addItems(["Fit", "100%", "200%", "300%"])
        self.zoom.currentTextChanged.connect(self._show_pixmap)
        self.info = QLabel("")
        self.info.setObjectName("muted")
        self.info.setWordWrap(True)
        self.note = QLabel("Preview only: windowed 8-bit display. Original pixel values are not changed.")
        self.note.setObjectName("muted")

        controls = QHBoxLayout()
        for w in (QLabel("Center"), self.center, QLabel("Width"), self.width, reset,
                  QLabel("Zoom"), self.zoom):
            controls.addWidget(w)
        controls.addStretch(1)
        frames = QHBoxLayout()
        frames.addWidget(self.frame_label)
        frames.addWidget(self.frame_slider, 1)

        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.addLayout(controls)
        rl.addWidget(self.scroll, 1)
        rl.addLayout(frames)
        rl.addWidget(self.info)
        rl.addWidget(self.note)

        split = QSplitter()
        split.addWidget(self.files)
        split.addWidget(right)
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 4)

        self.taskbar = TaskBar(state)
        lay = QVBoxLayout(self)
        lay.addWidget(heading("Image viewer", "Browse images and multi-frame files; adjust window center/width for grayscale."))
        lay.addWidget(split, 1)
        lay.addWidget(self.taskbar)
        state.changed.connect(self._refresh)
        self._refresh()

    def _refresh(self) -> None:
        self._paths = [r["path"] for r in self.state.records]
        self.files.blockSignals(True)
        self.files.clear()
        for r in self.state.records:
            self.files.addItem(f"{Path(r['path']).name}   [{r['modality'] or '?'}]")
        self.files.blockSignals(False)
        self._img = None
        self.canvas.setPixmap(QPixmap())
        self.canvas.setText("Select a file" if self._paths else "Import a dataset first")

    def _select(self, row: int) -> None:
        if row < 0 or row >= len(self._paths):
            return
        path = self._paths[row]
        self.taskbar.run("load image", lambda cancel, progress: load_image(path), self._loaded)

    def _loaded(self, img: LoadedImage) -> None:
        self._img = img
        for w in (self.center, self.width, self.frame_slider):
            w.blockSignals(True)
        self.center.setValue(img.default_center)
        self.width.setValue(img.default_width)
        self.frame_slider.setRange(0, img.frame_count - 1)
        self.frame_slider.setValue(0)
        for w in (self.center, self.width, self.frame_slider):
            w.blockSignals(False)
        for w in (self.center, self.width):
            w.setEnabled(not img.is_color)
        ds = img.ds
        self.info.setText(
            f"{ds.get('Rows', '?')} x {ds.get('Columns', '?')}, {img.frame_count} frame(s), "
            f"{img.photometric or 'unknown photometric'}, {ds.get('BitsStored', '?')} bits stored"
            + (", color" if img.is_color else ", grayscale"))
        self._redraw()

    def _reset_window(self) -> None:
        if self._img:
            self.center.setValue(self._img.default_center)
            self.width.setValue(self._img.default_width)

    def _redraw(self) -> None:
        img = self._img
        if img is None:
            return
        idx = self.frame_slider.value()
        self.frame_label.setText(f"Frame {idx + 1} / {img.frame_count}")
        arr = render(img, idx, (self.center.value(), self.width.value()))
        h, w = arr.shape[:2]
        if arr.ndim == 2:
            qimg = QImage(arr.data, w, h, w, QImage.Format.Format_Grayscale8)
        else:
            qimg = QImage(arr.data, w, h, 3 * w, QImage.Format.Format_RGB888)
        self._pixmap = QPixmap.fromImage(qimg.copy())  # copy: numpy buffer is freed after this call
        self._show_pixmap()

    def _show_pixmap(self) -> None:
        if self._pixmap is None:
            return
        mode = self.zoom.currentText()
        if mode == "Fit":
            size = self.scroll.viewport().size()
            pix = self._pixmap.scaled(size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        else:
            factor = int(mode.rstrip("%")) / 100
            pix = self._pixmap.scaled(self._pixmap.size() * factor, Qt.AspectRatioMode.KeepAspectRatio,
                                      Qt.TransformationMode.FastTransformation)
        self.canvas.setPixmap(pix)

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().resizeEvent(event)
        if self.zoom.currentText() == "Fit":
            self._show_pixmap()
