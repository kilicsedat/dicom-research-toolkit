"""File-level anonymization: read source (read-only), write NEW files, verify, report.

Safety rules enforced here:
* output directory may not be inside any source location
* existing output files are never overwritten
* output paths are built from pseudonymous values only (no source file names)
* each written file is re-read to confirm it parses and that the study UID changed
"""
from __future__ import annotations

import re
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable

from ..dicom.reader import read_dicom, transfer_syntax
from .engine import Anonymizer
from .flags import burned_in_risks
from .profile import AnonymizationProfile

_SAFE = re.compile(r"[^0-9A-Za-z._-]")


class AnonError(Exception):
    pass


@dataclass
class FileOutcome:
    file_id: int
    source: str
    output: str
    status: str            # ok | error
    message: str = ""
    burned_in_reasons: list[str] = field(default_factory=list)


@dataclass
class RunResult:
    outcomes: list[FileOutcome] = field(default_factory=list)
    audit_rows: list[dict] = field(default_factory=list)
    key_map: dict[str, str] = field(default_factory=dict)  # original patient id -> pseudonym
    cancelled: bool = False

    @property
    def ok_count(self) -> int:
        return sum(o.status == "ok" for o in self.outcomes)

    @property
    def error_count(self) -> int:
        return sum(o.status == "error" for o in self.outcomes)


def _ensure_outside(out_dir: Path, source_roots: Iterable[Path]) -> None:
    out = out_dir.resolve()
    for root in source_roots:
        r = Path(root).resolve()
        if r.is_file():
            r = r.parent
        if out == r or r in out.parents:
            raise ValueError("output directory must not be inside a source location")


def _safe(name: str, fallback: str) -> str:
    cleaned = _SAFE.sub("_", name)
    return cleaned or fallback


def anonymize_paths(
    paths: Iterable[Path],
    out_dir: Path,
    profile: AnonymizationProfile,
    source_roots: Iterable[Path] = (),
    cancel: threading.Event | None = None,
    on_progress: Callable[[int, int], None] | None = None,
) -> RunResult:
    paths = [Path(p) for p in paths]
    out_dir = Path(out_dir)
    _ensure_outside(out_dir, list(source_roots) + [p.parent for p in paths])
    anon = Anonymizer(profile)
    cancel = cancel or threading.Event()
    result = RunResult()

    for i, p in enumerate(paths, 1):
        if cancel.is_set():
            result.cancelled = True
            break
        outcome = FileOutcome(i, str(p), "", "error")
        target: Path | None = None
        try:
            ds = read_dicom(p, "load")
            outcome.burned_in_reasons = burned_in_risks(ds)
            if not transfer_syntax(ds):
                raise AnonError("no File Meta / transfer syntax; cannot be written safely, skipped")
            orig_study = str(ds.get("StudyInstanceUID", ""))

            audit, pseudo, orig_pid = anon.anonymize_dataset(ds)

            series = _safe(str(ds.get("SeriesInstanceUID", "")), "no-series")
            name = _safe(str(ds.get("SOPInstanceUID", "")), f"file-{i:07d}")
            target = out_dir / pseudo / series / f"{name}.dcm"
            if target.exists():
                raise AnonError("output file already exists; not overwritten")
            target.parent.mkdir(parents=True, exist_ok=True)
            ds.save_as(str(target), enforce_file_format=True)

            check = read_dicom(target, "skip")
            if orig_study and str(check.get("StudyInstanceUID", "")) == orig_study:
                target.unlink()
                raise AnonError("verification failed: study UID unchanged in output")

            outcome.output = str(target)
            outcome.status = "ok"
            if orig_pid:
                result.key_map[orig_pid] = pseudo
            result.audit_rows.extend(
                {"file_id": i, "tag": a.tag, "keyword": a.keyword, "action": a.action, "depth": a.depth}
                for a in audit
            )
        except AnonError as exc:
            outcome.message = str(exc)
        except Exception as exc:  # noqa: BLE001 - report every failure, never skip silently
            outcome.message = f"{type(exc).__name__} while processing file"
        result.outcomes.append(outcome)
        if on_progress:
            on_progress(i, len(paths))
    return result
