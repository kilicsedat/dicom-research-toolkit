"""De-identification of one in-memory dataset.

Determinism: UIDs, pseudonym IDs and date offsets are derived with HMAC-SHA256 from
a user-held secret. The same secret therefore always maps the same input to the same
output, which keeps patient/study/series/instance relationships (and references
inside nested sequences) consistent across files and across runs.
Keep the secret private: anyone holding it can recompute the mapping.

This module never touches the filesystem.
"""
from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass
from datetime import datetime, timedelta

from pydicom.sequence import Sequence

from .profile import (
    DEFAULT_ACTIONS, FREE_TEXT_KEYWORDS, KEEP_UID_KEYWORDS, AnonymizationProfile,
)

DEID_METHOD = "DICOM Research Toolkit (PS3.15-informed profile)"  # LO, <= 64 chars


@dataclass(frozen=True)
class AuditRow:
    """One decision. Deliberately contains NO tag values."""
    tag: str
    keyword: str
    action: str
    depth: int


@dataclass
class _Ctx:
    pseudo: str
    offset_days: int


def _tag_str(tag) -> str:
    return f"({tag.group:04X},{tag.element:04X})"


def _shift_da(value: str, offset: int) -> str | None:
    v = value.strip()
    if len(v) != 8 or not v.isdigit():
        return None
    try:
        d = datetime.strptime(v, "%Y%m%d")
    except ValueError:
        return None
    return (d - timedelta(days=offset)).strftime("%Y%m%d")


class Anonymizer:
    def __init__(self, profile: AnonymizationProfile) -> None:
        profile.validate()
        if len(profile.secret) < 16:
            raise ValueError("profile.secret must be at least 16 characters")
        self.profile = profile
        self._key = profile.secret.encode("utf-8")
        self._actions = {**DEFAULT_ACTIONS, **profile.tag_actions}

    # ---- deterministic derivations -------------------------------------------------
    def _digest(self, label: str, value: str) -> bytes:
        return hmac.new(self._key, f"{label}\x1f{value}".encode("utf-8"), hashlib.sha256).digest()

    def new_uid(self, old: str) -> str:
        return "2.25." + str(int.from_bytes(self._digest("uid", old)[:16], "big"))

    def pseudonym_id(self, patient_key: str) -> str:
        return f"{self.profile.patient_id_prefix}-{self._digest('pid', patient_key).hex()[:10].upper()}"

    def date_offset_days(self, patient_key: str) -> int:
        n = int.from_bytes(self._digest("date", patient_key)[:4], "big")
        return 1 + n % self.profile.max_shift_days

    # ---- main entry ------------------------------------------------------------------
    def anonymize_dataset(self, ds) -> tuple[list[AuditRow], str, str]:
        """Mutate `ds` in memory. Returns (audit rows, pseudonym id, original patient id)."""
        orig_pid = str(ds.get("PatientID", "") or "")
        key = orig_pid or str(ds.get("StudyInstanceUID", ""))
        ctx = _Ctx(self.pseudonym_id(key), self.date_offset_days(key))
        audit: list[AuditRow] = []

        if self.profile.private_tags == "remove":
            count = [0]

            def _count(_d, e) -> None:
                if e.tag.is_private:
                    count[0] += 1

            ds.walk(_count)
            ds.remove_private_tags()
            if count[0]:
                audit.append(AuditRow("(odd,xxxx)", "PrivateAttributes", f"removed:{count[0]}", 0))

        self._process(ds, ctx, audit, 0)

        ds.PatientIdentityRemoved = "YES"
        ds.DeidentificationMethod = DEID_METHOD
        ds.LongitudinalTemporalInformationModified = (
            "UNMODIFIED" if self.profile.date_policy == "keep" else "MODIFIED"
        )
        meta = getattr(ds, "file_meta", None)
        if meta is not None and "MediaStorageSOPInstanceUID" in meta and "SOPInstanceUID" in ds:
            meta.MediaStorageSOPInstanceUID = ds.SOPInstanceUID
        return audit, ctx.pseudo, orig_pid

    # ---- decisions -------------------------------------------------------------------
    def _action_for(self, elem) -> str:
        kw = elem.keyword
        if kw in self._actions:
            return self._actions[kw]
        if elem.VR == "PN":
            return "replace:ANONYMIZED"
        if elem.VR == "UI":
            if kw.endswith("SOPClassUID") or kw in KEEP_UID_KEYWORDS:
                return "keep"
            return "uid"
        if elem.VR in ("DA", "DT"):
            return "date"
        if kw in FREE_TEXT_KEYWORDS:
            return f"text_{self.profile.free_text_policy}"
        return "keep"

    def _process(self, ds, ctx: _Ctx, audit: list[AuditRow], depth: int) -> None:
        for elem in list(ds):
            tag = elem.tag
            if tag.is_private:
                audit.append(AuditRow(_tag_str(tag), "Private", "retained_private", depth))
                continue
            act = self._action_for(elem)
            ts, kw = _tag_str(tag), elem.keyword
            explicit = kw in self._actions

            if act == "remove" or act == "text_remove":
                del ds[tag]
                audit.append(AuditRow(ts, kw, "removed", depth))
                continue
            if act == "empty":
                elem.value = Sequence() if elem.VR == "SQ" else ""
                audit.append(AuditRow(ts, kw, "emptied", depth))
                continue
            if act.startswith("replace:"):
                elem.value = act.split(":", 1)[1]
                audit.append(AuditRow(ts, kw, "replaced", depth))
                continue
            if act in ("pseudonym_id", "pseudonym_name"):
                elem.value = ctx.pseudo
                audit.append(AuditRow(ts, kw, "replaced_pseudonym", depth))
                continue
            if act == "uid":
                old = elem.value
                if isinstance(old, (list, tuple)) or elem.VM > 1:
                    elem.value = [self.new_uid(str(u)) for u in old]
                elif str(old):
                    elem.value = self.new_uid(str(old))
                audit.append(AuditRow(ts, kw, "uid_remapped", depth))
                continue
            if act == "date":
                self._do_date(elem, ctx, audit, ts, kw, depth)
                continue
            if act == "text_flag":
                audit.append(AuditRow(ts, kw, "flagged_free_text", depth))
                continue
            if act == "keep" and explicit:
                audit.append(AuditRow(ts, kw, "retained", depth))

            if elem.VR == "SQ":
                for item in elem.value:
                    self._process(item, ctx, audit, depth + 1)

    def _do_date(self, elem, ctx: _Ctx, audit: list[AuditRow], ts: str, kw: str, depth: int) -> None:
        policy = self.profile.date_policy
        if policy == "keep":
            audit.append(AuditRow(ts, kw, "retained_date", depth))
            return
        if policy == "remove":
            elem.value = ""
            audit.append(AuditRow(ts, kw, "emptied_date", depth))
            return
        raw = str(elem.value)
        if not raw:
            return
        shifted = _shift_da(raw[:8], ctx.offset_days) if len(raw) >= 8 else None
        if shifted is None:
            elem.value = ""
            audit.append(AuditRow(ts, kw, "emptied_unparseable_date", depth))
            return
        elem.value = shifted + raw[8:] if elem.VR == "DT" else shifted
        audit.append(AuditRow(ts, kw, "date_shifted", depth))
