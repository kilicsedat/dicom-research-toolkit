"""Central DICOM reading. All other modules read files through here.

Error messages deliberately never contain tag values (they could be patient data).
"""
from __future__ import annotations

from pathlib import Path
from typing import Literal

import pydicom

PixelMode = Literal["skip", "defer", "load"]

_IDENTIFYING = ("SOPClassUID", "SOPInstanceUID", "Modality", "StudyInstanceUID", "Rows", "PatientID")


class ReadError(Exception):
    def __init__(self, path: Path, reason: str) -> None:
        super().__init__(f"{Path(path).name}: {reason}")
        self.path = Path(path)
        self.reason = reason


def read_dicom(path: Path | str, pixels: PixelMode = "skip"):
    """Read a DICOM file read-only.

    pixels="skip"  : stop before pixel data (fast; metadata only)
    pixels="defer" : pixel data stays on disk but its presence is known
    pixels="load"  : everything in memory
    """
    path = Path(path)
    try:
        if pixels == "skip":
            ds = pydicom.dcmread(str(path), stop_before_pixels=True, force=True)
        elif pixels == "defer":
            ds = pydicom.dcmread(str(path), defer_size="1 KB", force=True)
        else:
            ds = pydicom.dcmread(str(path), force=True)
    except Exception as exc:  # noqa: BLE001 - pydicom raises many types
        raise ReadError(path, f"unreadable as DICOM ({type(exc).__name__})") from exc
    if not any(k in ds for k in _IDENTIFYING):
        raise ReadError(path, "no recognisable DICOM data set content")
    return ds


def transfer_syntax(ds) -> str:
    meta = getattr(ds, "file_meta", None)
    if meta is None:
        return ""
    ts = meta.get("TransferSyntaxUID")
    return str(ts) if ts else ""
