"""Duplicate candidates from several signals. Nothing here deletes or moves files.

Kinds, from strongest to weakest evidence:
  exact_file        byte-identical files
  same_sop_uid      same SOPInstanceUID (may differ in content: needs review)
  identical_pixels  same stored pixel data, headers may differ (e.g. re-anonymised copy)
  metadata_match    same study/series/instance number/size but different SOP UID:
                    could be a repeated acquisition, NOT necessarily a duplicate
"""
from __future__ import annotations

import hashlib
from collections import defaultdict
from pathlib import Path
from typing import Iterable

from ..dicom.reader import ReadError, read_dicom
from .exact import find_exact_duplicates

NOTES = {
    "exact_file": "byte-identical files",
    "same_sop_uid": "same SOPInstanceUID; contents may differ, inspect before deciding",
    "identical_pixels": "identical pixel data; headers may differ (e.g. a re-anonymised copy)",
    "metadata_match": "same study/series/instance/size but different SOP UID; may be a repeated acquisition",
}


def pixel_fingerprint(path: Path) -> str | None:
    """SHA-256 of the stored (possibly compressed) PixelData bytes."""
    try:
        ds = read_dicom(path, "load")
    except ReadError:
        return None
    if "PixelData" not in ds:
        return None
    return hashlib.sha256(bytes(ds["PixelData"].value)).hexdigest()


def find_same_sop_uid(records: list[dict]) -> list[list[str]]:
    groups: dict[str, list[str]] = defaultdict(list)
    for r in records:
        if r["sop_uid"]:
            groups[r["sop_uid"]].append(r["path"])
    return [g for g in groups.values() if len(g) > 1]


def find_metadata_matches(records: list[dict]) -> list[list[str]]:
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in records:
        if r["study_uid"] and r["series_uid"] and r["instance_number"] is not None:
            groups[(r["study_uid"], r["series_uid"], r["instance_number"], r["rows"], r["columns"])].append(r)
    return [[r["path"] for r in g] for g in groups.values() if len({r["sop_uid"] for r in g}) > 1]


def find_pixel_duplicates(paths: Iterable[Path]) -> list[list[str]]:
    groups: dict[str, list[str]] = defaultdict(list)
    for p in paths:
        fp = pixel_fingerprint(Path(p))
        if fp:
            groups[fp].append(str(p))
    return [g for g in groups.values() if len(g) > 1]


def duplicate_report(records: list[dict]) -> list[dict]:
    """Flat rows (group_id, kind, path, note) ready for CSV/Excel export."""
    paths = [Path(r["path"]) for r in records]
    found = {
        "exact_file": [[str(p) for p in g] for g in find_exact_duplicates(paths)],
        "same_sop_uid": find_same_sop_uid(records),
        "identical_pixels": find_pixel_duplicates(paths),
        "metadata_match": find_metadata_matches(records),
    }
    rows: list[dict] = []
    gid = 0
    for kind, groups in found.items():
        for group in groups:
            gid += 1
            for path in group:
                rows.append({"group_id": gid, "kind": kind, "path": path, "note": NOTES[kind]})
    return rows
