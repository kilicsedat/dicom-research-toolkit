"""Heuristics that FLAG possible identifying content outside ordinary metadata.

These are warnings for human review. They do not detect or remove burned-in text.
"""
from __future__ import annotations

_BURN_IN_PRONE = {"US", "SC", "XA", "RF", "CR", "DX", "MG", "OT", "ES", "XC", "VL"}
_TEXT_OBJECTS = {"SR", "PR", "KO", "DOC"}


def burned_in_risks(ds) -> list[str]:
    reasons: list[str] = []
    modality = str(ds.get("Modality", "")).upper()
    declared = str(ds.get("BurnedInAnnotation", "")).upper()

    if declared == "YES":
        reasons.append("BurnedInAnnotation is YES: pixel data contains annotation text")
    elif not declared and modality in _BURN_IN_PRONE:
        reasons.append(f"modality {modality} often contains burned-in text and BurnedInAnnotation is not declared")

    image_type = ds.get("ImageType")
    if image_type is not None and any(
        str(v).upper() in ("SECONDARY", "SCREEN SAVE") for v in image_type
    ):
        reasons.append("secondary capture / screen save image: may be a screenshot with text")

    if any(0x6000 <= t.group <= 0x601E and t.group % 2 == 0 for t in ds.keys()):
        reasons.append("overlay planes present: overlay data may contain text")

    if modality in _TEXT_OBJECTS or "EncapsulatedDocument" in ds:
        reasons.append("structured report / presentation state / document: free text may contain identifiers")

    return reasons
