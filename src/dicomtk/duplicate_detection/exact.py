"""Exact-duplicate detection by streamed SHA-256. Never deletes anything."""
from __future__ import annotations

import hashlib
from collections import defaultdict
from pathlib import Path
from typing import Iterable


def sha256_file(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while block := fh.read(chunk):
            h.update(block)
    return h.hexdigest()


def find_exact_duplicates(paths: Iterable[Path]) -> list[list[Path]]:
    """Group byte-identical files. Size is checked first so unique-size files
    are never hashed. Returns only groups with more than one member."""
    by_size: dict[int, list[Path]] = defaultdict(list)
    for p in paths:
        by_size[Path(p).stat().st_size].append(Path(p))
    groups: list[list[Path]] = []
    for same_size in by_size.values():
        if len(same_size) < 2:
            continue
        by_hash: dict[str, list[Path]] = defaultdict(list)
        for p in same_size:
            by_hash[sha256_file(p)].append(p)
        groups.extend(g for g in by_hash.values() if len(g) > 1)
    return groups
