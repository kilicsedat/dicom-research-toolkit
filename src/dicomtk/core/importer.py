"""Dataset importer: recursive scanning, ZIP support, cancellation, summary.

Source files are only ever opened read-only. ZIP members are extracted into a
caller-supplied staging directory (never next to the source archive).
"""
from __future__ import annotations

import threading
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Iterator

from ..dicom.sniff import SniffResult, sniff_file

ProgressCb = Callable[[int, int], None]  # (files_done, files_discovered)


@dataclass
class ImportSummary:
    discovered: int = 0
    valid_candidates: int = 0  # PART10 + LIKELY_RAW; full parse happens later
    part10: int = 0
    likely_raw: int = 0
    not_dicom: int = 0
    unreadable: int = 0
    skipped_duplicates: int = 0
    total_bytes: int = 0
    cancelled: bool = False
    candidate_paths: list[Path] = field(default_factory=list)
    problems: list[tuple[Path, str]] = field(default_factory=list)


def _iter_files(roots: Iterable[Path]) -> Iterator[Path]:
    for root in roots:
        if root.is_file():
            yield root
        elif root.is_dir():
            for p in sorted(root.rglob("*")):
                if p.is_file():
                    yield p


def _safe_extract(zip_path: Path, staging: Path) -> list[Path]:
    """Extract members, rejecting path traversal (zip-slip)."""
    out_dir = staging / zip_path.stem
    out_dir.mkdir(parents=True, exist_ok=True)
    base = out_dir.resolve()
    extracted: list[Path] = []
    with zipfile.ZipFile(zip_path) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            target = (out_dir / info.filename).resolve()
            if base != target and base not in target.parents:
                raise ValueError(f"unsafe path in archive: {info.filename!r}")
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as src, open(target, "wb") as dst:
                while chunk := src.read(1 << 20):
                    dst.write(chunk)
            extracted.append(target)
    return extracted


def import_paths(
    inputs: Iterable[Path],
    staging_dir: Path,
    cancel: threading.Event | None = None,
    on_progress: ProgressCb | None = None,
) -> ImportSummary:
    cancel = cancel or threading.Event()
    summary = ImportSummary()
    seen: set[Path] = set()

    files: list[Path] = []
    for p in _iter_files([Path(i) for i in inputs]):
        if p.suffix.lower() == ".zip" and zipfile.is_zipfile(p):
            try:
                files.extend(_safe_extract(p, staging_dir))
            except (ValueError, zipfile.BadZipFile, OSError) as exc:
                summary.problems.append((p, str(exc)))
        else:
            files.append(p)

    total = len(files)
    for done, p in enumerate(files, start=1):
        if cancel.is_set():
            summary.cancelled = True
            break
        summary.discovered += 1
        real = p.resolve()
        if real in seen:
            summary.skipped_duplicates += 1
            continue
        seen.add(real)
        try:
            summary.total_bytes += p.stat().st_size
        except OSError:
            pass
        result = sniff_file(p)
        if result is SniffResult.PART10:
            summary.part10 += 1
            summary.candidate_paths.append(p)
        elif result is SniffResult.LIKELY_RAW:
            summary.likely_raw += 1
            summary.candidate_paths.append(p)
        elif result is SniffResult.UNREADABLE:
            summary.unreadable += 1
            summary.problems.append((p, "could not be opened"))
        else:
            summary.not_dicom += 1
        if on_progress:
            on_progress(done, total)
    summary.valid_candidates = summary.part10 + summary.likely_raw
    return summary
