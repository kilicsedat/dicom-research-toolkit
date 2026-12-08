"""Validation. Findings are classified by severity AND by category:

* conformance : the file departs from the DICOM standard
* quality     : the file is readable but may be a problem for a research dataset

A readable but non-conformant file is NOT reported as corrupted.
"""
from __future__ import annotations

import re
import threading
from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable, Iterable

from ..dicom.index import collect_records
from ..dicom.reader import ReadError, read_dicom

_UID_RE = re.compile(r"^(0|[1-9][0-9]*)(\.(0|[1-9][0-9]*))*$")
_NON_IMAGE = {"SR", "PR", "KO", "DOC", "REG", "RWV", "PLAN", "RTPLAN", "RTSTRUCT", "RTDOSE", "AU", "ECG"}
_REQUIRED_UIDS = ("SOPClassUID", "SOPInstanceUID", "StudyInstanceUID", "SeriesInstanceUID")


@dataclass(frozen=True)
class Finding:
    severity: str   # critical | warning | info
    category: str   # conformance | quality
    code: str
    message: str
    path: str

    def as_dict(self) -> dict:
        return asdict(self)


def is_valid_uid(value: str) -> bool:
    return 0 < len(value) <= 64 and bool(_UID_RE.match(value))


def check_dataset(path: Path, ds) -> list[Finding]:
    f: list[Finding] = []
    p = str(path)

    for kw in _REQUIRED_UIDS:
        v = str(ds.get(kw, "") or "")
        if not v:
            f.append(Finding("critical", "conformance", f"MISSING_{kw.upper()}", f"{kw} is missing", p))
        elif not is_valid_uid(v):
            f.append(Finding("warning", "conformance", f"INVALID_{kw.upper()}", f"{kw} is not a valid UID", p))

    modality = str(ds.get("Modality", "") or "")
    if not modality:
        f.append(Finding("warning", "conformance", "MISSING_MODALITY", "Modality is missing", p))
    if not ds.get("PatientID"):
        f.append(Finding("warning", "quality", "MISSING_PATIENT_ID", "PatientID is missing or empty", p))
    if not ds.get("StudyDate"):
        f.append(Finding("info", "quality", "MISSING_STUDY_DATE", "StudyDate is missing or empty", p))

    meta = getattr(ds, "file_meta", None)
    ts = meta.get("TransferSyntaxUID") if meta else None
    if not ts:
        f.append(Finding("warning", "conformance", "MISSING_TRANSFER_SYNTAX",
                         "no File Meta transfer syntax (file may lack a Part 10 header)", p))
    else:
        try:
            if ts.is_compressed:
                f.append(Finding("info", "quality", "COMPRESSED_TRANSFER_SYNTAX",
                                 f"compressed transfer syntax ({ts.name}); decoding needs a codec", p))
        except AttributeError:
            pass

    if modality not in _NON_IMAGE:
        if "PixelData" not in ds:
            f.append(Finding("warning", "quality", "MISSING_PIXEL_DATA",
                             "no PixelData in an object expected to be an image", p))
        else:
            rows, cols = ds.get("Rows"), ds.get("Columns")
            if not rows or not cols or int(rows) <= 0 or int(cols) <= 0:
                f.append(Finding("warning", "conformance", "BAD_DIMENSIONS", "Rows/Columns missing or not positive", p))
            if ds.get("BitsAllocated") not in (1, 8, 16, 32, 64):
                f.append(Finding("warning", "conformance", "BAD_BITS_ALLOCATED", "BitsAllocated has an unusual value", p))
            if ds.get("PixelRepresentation") not in (0, 1):
                f.append(Finding("warning", "conformance", "BAD_PIXEL_REPRESENTATION", "PixelRepresentation is not 0 or 1", p))
            photo = str(ds.get("PhotometricInterpretation", ""))
            if photo.startswith("MONOCHROME") and ds.get("SamplesPerPixel") not in (None, 1):
                f.append(Finding("warning", "conformance", "SAMPLES_PHOTOMETRIC_MISMATCH",
                                 "SamplesPerPixel is not 1 for a MONOCHROME image", p))
    return f


def check_collection(records: list[dict]) -> list[Finding]:
    f: list[Finding] = []

    by_sop: dict[str, list[dict]] = defaultdict(list)
    for r in records:
        if r["sop_uid"]:
            by_sop[r["sop_uid"]].append(r)
    for group in by_sop.values():
        if len(group) > 1:
            for r in group:
                f.append(Finding("warning", "quality", "DUPLICATE_SOP_INSTANCE_UID",
                                 f"SOPInstanceUID shared by {len(group)} files", r["path"]))

    by_series: dict[str, list[dict]] = defaultdict(list)
    for r in records:
        if r["series_uid"]:
            by_series[r["series_uid"]].append(r)
    for rs in by_series.values():
        first = rs[0]["path"]
        if len({r["study_uid"] for r in rs}) > 1:
            f.append(Finding("critical", "conformance", "SERIES_IN_MULTIPLE_STUDIES",
                             "one SeriesInstanceUID appears under several StudyInstanceUIDs", first))
        for key, code in (("modality", "SERIES_MODALITY_MIXED"),
                          ("frame_of_reference_uid", "SERIES_FRAME_OF_REFERENCE_MIXED"),
                          ("pixel_spacing", "SERIES_PIXEL_SPACING_MIXED"),
                          ("patient_key", "SERIES_PATIENT_MIXED")):
            if len({r[key] for r in rs}) > 1:
                f.append(Finding("warning", "quality", code, f"inconsistent {key} within a series", first))
        if len({(r["rows"], r["columns"]) for r in rs}) > 1:
            f.append(Finding("warning", "quality", "SERIES_DIMENSIONS_MIXED",
                             "images in one series have different Rows/Columns", first))
        nums = sorted({r["instance_number"] for r in rs if r["instance_number"] is not None})
        if len(nums) >= 3 and nums == sorted(nums):
            missing = (nums[-1] - nums[0] + 1) - len(nums)
            if missing > 0:
                f.append(Finding("info", "quality", "POSSIBLE_MISSING_INSTANCES",
                                 f"InstanceNumber gaps: about {missing} instance(s) may be missing", first))
    return f


def validate_paths(
    paths: Iterable[Path],
    cancel: threading.Event | None = None,
    on_progress: Callable[[int, int], None] | None = None,
) -> tuple[list[Finding], list[dict]]:
    paths = [Path(p) for p in paths]
    findings: list[Finding] = []
    cancel = cancel or threading.Event()

    def per_file(path: Path, ds) -> None:
        findings.extend(check_dataset(path, ds))

    records, errors = collect_records(paths, cancel, on_progress, keep_datasets=per_file)
    for path, reason in errors:
        findings.append(Finding("critical", "conformance", "READ_FAIL", reason, str(path)))
    findings.extend(check_collection(records))
    return findings, records
