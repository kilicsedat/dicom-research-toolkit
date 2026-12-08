"""Compact per-file records used by profiling, validation and duplicate detection.

Only small scalar fields are kept in memory (never pixel arrays). The patient
identifier is stored only as a truncated hash so counts work without keeping raw IDs.
"""
from __future__ import annotations

import hashlib
import threading
from pathlib import Path
from typing import Callable, Iterable

from .reader import ReadError, read_dicom, transfer_syntax


def _s(ds, kw: str) -> str:
    v = ds.get(kw)
    return "" if v is None else str(v)


def _i(ds, kw: str):
    try:
        v = ds.get(kw)
        return None if v in (None, "") else int(v)
    except (TypeError, ValueError):
        return None


def _f(ds, kw: str):
    try:
        v = ds.get(kw)
        return None if v in (None, "") else float(v)
    except (TypeError, ValueError):
        return None


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8", "replace")).hexdigest()[:16] if value else ""


def extract_record(path: Path, ds) -> dict:
    spacing = ds.get("PixelSpacing")
    return {
        "path": str(path),
        "size": path.stat().st_size,
        "patient_key": _hash(_s(ds, "PatientID")),
        "study_uid": _s(ds, "StudyInstanceUID"),
        "series_uid": _s(ds, "SeriesInstanceUID"),
        "sop_uid": _s(ds, "SOPInstanceUID"),
        "sop_class_uid": _s(ds, "SOPClassUID"),
        "modality": _s(ds, "Modality"),
        "manufacturer": _s(ds, "Manufacturer"),
        "study_date": _s(ds, "StudyDate"),
        "rows": _i(ds, "Rows"),
        "columns": _i(ds, "Columns"),
        "number_of_frames": _i(ds, "NumberOfFrames") or 1,
        "pixel_spacing": "\\".join(str(x) for x in spacing) if spacing is not None else "",
        "slice_thickness": _f(ds, "SliceThickness"),
        "transfer_syntax": transfer_syntax(ds),
        "instance_number": _i(ds, "InstanceNumber"),
        "frame_of_reference_uid": _s(ds, "FrameOfReferenceUID"),
        "photometric": _s(ds, "PhotometricInterpretation"),
        "samples_per_pixel": _i(ds, "SamplesPerPixel"),
        "bits_allocated": _i(ds, "BitsAllocated"),
        "pixel_representation": _i(ds, "PixelRepresentation"),
        "has_pixel_data": "PixelData" in ds,
    }


def collect_records(
    paths: Iterable[Path],
    cancel: threading.Event | None = None,
    on_progress: Callable[[int, int], None] | None = None,
    keep_datasets: Callable | None = None,
) -> tuple[list[dict], list[tuple[Path, str]]]:
    """Read every path; return (records, errors). Errors are never dropped silently.

    keep_datasets: optional callback(path, ds) for per-file checks done while the
    header is already open (the dataset is not retained).
    """
    paths = [Path(p) for p in paths]
    cancel = cancel or threading.Event()
    records: list[dict] = []
    errors: list[tuple[Path, str]] = []
    for n, p in enumerate(paths, 1):
        if cancel.is_set():
            break
        try:
            ds = read_dicom(p, "defer")
            records.append(extract_record(p, ds))
            if keep_datasets:
                keep_datasets(p, ds)
        except ReadError as exc:
            errors.append((p, exc.reason))
        except OSError as exc:
            errors.append((p, f"file access error ({type(exc).__name__})"))
        if on_progress:
            on_progress(n, len(paths))
    return records, errors
