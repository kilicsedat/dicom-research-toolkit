"""Lightweight DICOM file detection that does not depend on pydicom.

A file is classified by content, never by extension:

* ``PART10``  - has the 128-byte preamble followed by the ``DICM`` magic.
* ``LIKELY_RAW`` - no magic, but the first bytes look like a DICOM data set
  (a group 0008 element in implicit/explicit VR little endian). These files
  exist in the wild (no preamble) and need full parsing to confirm.
* ``NOT_DICOM`` - anything else.
* ``UNREADABLE`` - the file could not be opened.

Full validation (is the dataset parseable, which transfer syntax) is done later
by the pydicom-based reader. This module is only the cheap first filter.
"""
from __future__ import annotations

from enum import Enum
from pathlib import Path


class SniffResult(str, Enum):
    PART10 = "part10"
    LIKELY_RAW = "likely_raw"
    NOT_DICOM = "not_dicom"
    UNREADABLE = "unreadable"


_PREAMBLE = 128
_MAGIC = b"DICM"


def _looks_like_raw_dataset(head: bytes) -> bool:
    """Heuristic for DICOM without a preamble: first element is in group 0008
    (or 0002 for stray meta headers) and has a plausible VR / length."""
    if len(head) < 8:
        return False
    group = int.from_bytes(head[0:2], "little")
    if group not in (0x0002, 0x0008):
        return False
    vr = head[4:6]
    if vr.isalpha() and vr.isupper():  # explicit VR little endian
        return True
    # implicit VR: 4-byte length follows the tag; require a small sane length
    length = int.from_bytes(head[4:8], "little")
    return length < 0x10000


def sniff_file(path: Path) -> SniffResult:
    try:
        with open(path, "rb") as fh:
            head = fh.read(_PREAMBLE + 8)
    except OSError:
        return SniffResult.UNREADABLE
    if len(head) >= _PREAMBLE + 4 and head[_PREAMBLE:_PREAMBLE + 4] == _MAGIC:
        return SniffResult.PART10
    if _looks_like_raw_dataset(head):
        return SniffResult.LIKELY_RAW
    return SniffResult.NOT_DICOM
