"""DICOM to PNG / JPEG / TIFF.

Two explicit modes, so nothing is silently discarded:

display : 8-bit, display-ready. Applies rescale slope/intercept and a window
          (user window, else the file's first Window Center/Width, else min-max).
          Information is lost by design (windowing, 8-bit).
raw     : stored pixel values are preserved bit-for-bit (grayscale only).
          Unsigned <=16-bit -> PNG or TIFF. Signed -> TIFF (32-bit signed).
          Rescale slope/intercept are NOT applied; a JSON sidecar records them.

Unsupported cases raise ConversionError with a reason; they are never skipped silently.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image

from ..dicom.reader import ReadError, read_dicom, transfer_syntax


class ConversionError(Exception):
    pass


@dataclass
class ConversionResult:
    source: str
    outputs: list[str] = field(default_factory=list)
    status: str = "ok"      # ok | error
    message: str = ""
    warnings: list[str] = field(default_factory=list)


def _first(value, default=None):
    if value is None:
        return default
    try:
        return float(value[0]) if isinstance(value, (list, tuple)) or getattr(value, "VM", 1) > 1 else float(value)
    except (TypeError, ValueError, IndexError):
        return default


def _to_display_gray(frame: np.ndarray, ds, window: tuple[float, float] | None) -> np.ndarray:
    x = frame.astype(np.float32)
    x = x * float(ds.get("RescaleSlope", 1) or 1) + float(ds.get("RescaleIntercept", 0) or 0)
    if window is None:
        c, w = _first(ds.get("WindowCenter")), _first(ds.get("WindowWidth"))
        window = (c, w) if c is not None and w else None
    if window:
        lo, hi = window[0] - window[1] / 2, window[0] + window[1] / 2
    else:
        lo, hi = float(x.min()), float(x.max())
    out = np.clip((x - lo) / max(hi - lo, 1e-6), 0, 1) * 255
    if str(ds.get("PhotometricInterpretation", "")) == "MONOCHROME1":
        out = 255 - out
    return out.astype(np.uint8)


def _to_display_color(frame: np.ndarray, ds) -> np.ndarray:
    if frame.dtype == np.uint8:
        return frame
    bits = int(ds.get("BitsStored", 16))
    return np.clip(frame.astype(np.float32) / ((1 << bits) - 1) * 255, 0, 255).astype(np.uint8)


def _decode_frames(ds) -> list[np.ndarray]:
    ts = transfer_syntax(ds)
    try:
        arr = ds.pixel_array
    except Exception as exc:  # noqa: BLE001
        raise ConversionError(
            f"cannot decode pixel data ({type(exc).__name__}); transfer syntax {ts or 'unknown'}. "
            "A decoder plugin (e.g. pylibjpeg or GDCM) may be required."
        ) from exc
    photo = str(ds.get("PhotometricInterpretation", ""))
    if photo == "PALETTE COLOR":
        raise ConversionError("PALETTE COLOR images are not supported yet")
    n = int(ds.get("NumberOfFrames", 1) or 1)
    frames = [arr[i] for i in range(n)] if n > 1 else [arr]
    if photo in ("YBR_FULL", "YBR_FULL_422") and int(ds.get("SamplesPerPixel", 1)) == 3:
        try:
            from pydicom.pixels import convert_color_space
        except ImportError:  # older layout
            from pydicom.pixel_data_handlers.util import convert_color_space
        frames = [convert_color_space(f, photo, "RGB") for f in frames]
    return frames


def convert_file(
    path: Path,
    out_dir: Path,
    fmt: str = "png",
    mode: str = "display",
    window: tuple[float, float] | None = None,
) -> ConversionResult:
    path, out_dir = Path(path), Path(out_dir)
    fmt = fmt.lower().lstrip(".")
    res = ConversionResult(source=str(path))
    try:
        if fmt not in ("png", "jpeg", "jpg", "tiff", "tif"):
            raise ConversionError(f"unsupported output format {fmt!r}")
        if mode not in ("display", "raw"):
            raise ConversionError("mode must be 'display' or 'raw'")
        ext = {"jpeg": "jpg", "tif": "tiff"}.get(fmt, fmt)
        try:
            ds = read_dicom(path, "load")
        except ReadError as exc:
            raise ConversionError(exc.reason) from exc
        if "PixelData" not in ds:
            raise ConversionError("no pixel data in this object")

        frames = _decode_frames(ds)
        spp = int(ds.get("SamplesPerPixel", 1))
        signed = int(ds.get("PixelRepresentation", 0)) == 1
        out_dir.mkdir(parents=True, exist_ok=True)

        if mode == "raw":
            if spp != 1:
                raise ConversionError("raw mode supports grayscale only; use display mode for color")
            if ext == "jpg":
                raise ConversionError("JPEG is 8-bit lossy and cannot preserve raw values")
            if signed and ext == "png":
                raise ConversionError("signed pixel data cannot be stored losslessly in PNG; use TIFF")
            if int(ds.get("BitsAllocated", 16)) > 16 and not signed:
                raise ConversionError("raw mode supports at most 16-bit unsigned data")

        for i, frame in enumerate(frames):
            suffix = f"_f{i + 1:04d}" if len(frames) > 1 else ""
            target = out_dir / f"{path.stem}{suffix}.{ext}"
            if target.exists():
                raise ConversionError(f"{target.name} already exists; not overwritten")
            if mode == "display":
                img = _to_display_color(frame, ds) if spp == 3 else _to_display_gray(frame, ds, window)
                Image.fromarray(img).save(target)
            else:
                arr = frame.astype(np.int32) if signed else (
                    frame if frame.dtype in (np.uint8, np.uint16) else frame.astype(np.uint16))
                Image.fromarray(arr).save(target)
            res.outputs.append(str(target))

        if mode == "raw":
            sidecar = out_dir / f"{path.stem}.raw.json"
            sidecar.write_text(json.dumps({
                "note": "stored pixel values; rescale NOT applied",
                "RescaleSlope": float(ds.get("RescaleSlope", 1) or 1),
                "RescaleIntercept": float(ds.get("RescaleIntercept", 0) or 0),
                "PixelRepresentation": int(signed),
                "BitsStored": int(ds.get("BitsStored", 0) or 0),
                "PhotometricInterpretation": str(ds.get("PhotometricInterpretation", "")),
            }, indent=2), encoding="utf-8")
            res.warnings.append("raw values saved; apply RescaleSlope/Intercept from the .raw.json sidecar for HU/physical units")
    except ConversionError as exc:
        res.status, res.message = "error", str(exc)
    except Exception as exc:  # noqa: BLE001
        res.status, res.message = "error", f"{type(exc).__name__} during conversion"
    return res
