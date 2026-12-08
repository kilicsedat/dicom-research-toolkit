"""Metadata flattening, search and key-tag summaries."""
from __future__ import annotations

from dataclasses import dataclass

KEY_KEYWORDS = [
    "PatientID", "PatientName", "PatientBirthDate", "PatientSex", "StudyDate",
    "StudyDescription", "StudyInstanceUID", "SeriesDescription", "SeriesInstanceUID",
    "Modality", "Manufacturer", "InstitutionName", "ImageOrientationPatient",
    "ImagePositionPatient", "PixelSpacing", "SliceThickness", "Rows", "Columns",
    "BitsAllocated", "SOPClassUID", "SOPInstanceUID",
]  # Transfer Syntax UID lives in the file meta; see key_summary()

SENSITIVE_KEYWORDS = frozenset({
    "PatientID", "PatientName", "PatientBirthDate", "PatientBirthTime", "PatientAddress",
    "PatientTelephoneNumbers", "OtherPatientIDs", "OtherPatientNames", "PatientAge",
    "PatientWeight", "PatientSize", "AccessionNumber", "StudyID", "InstitutionName",
    "InstitutionAddress", "ReferringPhysicianName", "PerformingPhysicianName",
    "OperatorsName", "PhysiciansOfRecord", "StationName", "DeviceSerialNumber",
    "PatientComments", "StudyComments", "ImageComments", "MedicalRecordLocator",
})

_BINARY_VRS = {"OB", "OW", "OF", "OD", "OL", "OV", "UN"}


@dataclass(frozen=True)
class ElementRow:
    depth: int
    path: str
    tag: str
    keyword: str
    vr: str
    value: str
    sensitive: bool


def _tag_str(tag) -> str:
    return f"({tag.group:04X},{tag.element:04X})"


def format_value(elem, max_len: int = 200) -> str:
    if elem.VR in _BINARY_VRS:
        try:
            return f"<binary {len(elem.value)} bytes>"
        except Exception:  # noqa: BLE001
            return "<binary>"
    if elem.VR == "SQ":
        return f"<sequence, {len(elem.value)} item(s)>"
    text = str(elem.value)
    return text if len(text) <= max_len else text[: max_len - 1] + "…"


def _walk(ds, depth: int, prefix: str, out: list[ElementRow]) -> None:
    for elem in ds:
        kw = elem.keyword or "Private"
        path = f"{prefix}{_tag_str(elem.tag)}"
        out.append(ElementRow(
            depth, path, _tag_str(elem.tag), kw, elem.VR, format_value(elem),
            kw in SENSITIVE_KEYWORDS or elem.tag.is_private,
        ))
        if elem.VR == "SQ":
            for i, item in enumerate(elem.value):
                _walk(item, depth + 1, f"{path}[{i}]/", out)


def flatten(ds, include_meta: bool = True) -> list[ElementRow]:
    rows: list[ElementRow] = []
    meta = getattr(ds, "file_meta", None)
    if include_meta and meta:
        _walk(meta, 0, "meta:", rows)
    _walk(ds, 0, "", rows)
    return rows


def search(rows: list[ElementRow], query: str) -> list[ElementRow]:
    q = query.strip().lower()
    if not q:
        return list(rows)
    q_plain = q.strip("()").replace(" ", "")
    return [
        r for r in rows
        if q in r.keyword.lower() or q in r.value.lower() or q in r.tag.lower()
        or q_plain in r.tag.lower().strip("()")
    ]


def key_summary(ds) -> dict[str, str]:
    out = {kw: ("" if ds.get(kw) is None else str(ds.get(kw))) for kw in KEY_KEYWORDS}
    meta = getattr(ds, "file_meta", None)
    ts = meta.get("TransferSyntaxUID") if meta else None
    out["TransferSyntaxUID"] = str(ts) if ts else ""
    return out
