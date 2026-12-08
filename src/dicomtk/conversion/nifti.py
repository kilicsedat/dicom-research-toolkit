"""One DICOM series -> one NIfTI volume (via SimpleITK).

Only attempted when the series is a clean single-frame grayscale stack with
position/orientation data and uniform slice spacing. Anything else raises
ConversionError: NOT every DICOM object can become a NIfTI volume.
Orientation and spacing are taken from ImagePositionPatient/ImageOrientationPatient
by ITK; verify results against a known dataset before relying on them.
"""
from __future__ import annotations

from pathlib import Path
from typing import Sequence

import numpy as np

from ..dicom.reader import ReadError, read_dicom
from .images import ConversionError


def convert_series_to_nifti(paths: Sequence[Path], out_path: Path) -> Path:
    import SimpleITK as sitk  # optional dependency, imported lazily

    out_path = Path(out_path)
    if out_path.exists():
        raise ConversionError(f"{out_path.name} already exists; not overwritten")
    if len(paths) < 2:
        raise ConversionError("a volume needs at least 2 slices")

    items = []
    for p in paths:
        try:
            ds = read_dicom(p, "skip")
        except ReadError as exc:
            raise ConversionError(exc.reason) from exc
        items.append((Path(p), ds))

    first = items[0][1]
    if len({str(ds.get("SeriesInstanceUID", "")) for _, ds in items}) != 1:
        raise ConversionError("files belong to different series")
    if len({(ds.get("Rows"), ds.get("Columns")) for _, ds in items}) != 1:
        raise ConversionError("slices have different dimensions")
    if any(int(ds.get("NumberOfFrames", 1) or 1) > 1 for _, ds in items):
        raise ConversionError("multi-frame objects are not supported for NIfTI conversion")
    if int(first.get("SamplesPerPixel", 1)) != 1:
        raise ConversionError("only grayscale series can be converted to NIfTI")
    for _, ds in items:
        if "ImagePositionPatient" not in ds or "ImageOrientationPatient" not in ds:
            raise ConversionError("missing ImagePositionPatient/ImageOrientationPatient")

    iop = np.array([float(v) for v in first.ImageOrientationPatient])
    normal = np.cross(iop[:3], iop[3:])
    keyed = sorted(items, key=lambda it: float(np.dot(normal, [float(v) for v in it[1].ImagePositionPatient])))
    pos = np.array([float(np.dot(normal, [float(v) for v in ds.ImagePositionPatient])) for _, ds in keyed])
    gaps = np.diff(pos)
    if gaps.size and (np.abs(gaps - gaps.mean()) > 1e-2 * max(abs(gaps.mean()), 1e-6)).any():
        raise ConversionError("non-uniform slice spacing (gaps or overlaps); not converted")

    reader = sitk.ImageSeriesReader()
    reader.SetFileNames([str(p) for p, _ in keyed])
    image = reader.Execute()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sitk.WriteImage(image, str(out_path))
    return out_path
