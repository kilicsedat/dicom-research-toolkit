"""Display-ready previews for the image viewer (UI independent).

Preview pixels are windowed 8-bit data for LOOKING at an image. They are not the
original pixel values; use the converter's raw mode when exact values matter.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ..dicom.reader import ReadError, read_dicom
from .images import ConversionError, _decode_frames, _first, _to_display_color, _to_display_gray


@dataclass
class LoadedImage:
    ds: object
    frames: list[np.ndarray]
    is_color: bool
    photometric: str
    default_center: float
    default_width: float

    @property
    def frame_count(self) -> int:
        return len(self.frames)


def default_window(ds, frame: np.ndarray) -> tuple[float, float]:
    c, w = _first(ds.get("WindowCenter")), _first(ds.get("WindowWidth"))
    if c is not None and w:
        return c, w
    x = frame.astype(np.float32) * float(ds.get("RescaleSlope", 1) or 1) + float(ds.get("RescaleIntercept", 0) or 0)
    lo, hi = float(x.min()), float(x.max())
    return (lo + hi) / 2, max(hi - lo, 1.0)


def load_image(path: Path | str) -> LoadedImage:
    """Decode all frames of one file. Raises ConversionError with a readable reason."""
    try:
        ds = read_dicom(Path(path), "load")
    except ReadError as exc:
        raise ConversionError(exc.reason) from exc
    if "PixelData" not in ds:
        raise ConversionError("this object has no pixel data (for example a report or structured document)")
    frames = _decode_frames(ds)
    color = int(ds.get("SamplesPerPixel", 1)) == 3
    center, width = (128.0, 256.0) if color else default_window(ds, frames[0])
    return LoadedImage(ds, frames, color, str(ds.get("PhotometricInterpretation", "")), center, width)


def render(img: LoadedImage, frame_index: int = 0, window: tuple[float, float] | None = None) -> np.ndarray:
    """Return an 8-bit array: (H, W) grayscale or (H, W, 3) RGB."""
    frame = img.frames[max(0, min(frame_index, img.frame_count - 1))]
    if img.is_color:
        return np.ascontiguousarray(_to_display_color(frame, img.ds))
    return np.ascontiguousarray(_to_display_gray(frame, img.ds, window or (img.default_center, img.default_width)))
