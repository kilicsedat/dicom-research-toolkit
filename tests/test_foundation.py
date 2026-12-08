import threading
import zipfile
from pathlib import Path

import pytest

from dicomtk.batch_processing.queue import JobQueue
from dicomtk.core.importer import import_paths
from dicomtk.dicom.sniff import SniffResult, sniff_file
from dicomtk.duplicate_detection.exact import find_exact_duplicates
from dicomtk.storage.db import Database


def make_part10(path: Path, extra: bytes = b"") -> Path:
    path.write_bytes(b"\x00" * 128 + b"DICM" + b"\x08\x00\x16\x00UI\x04\x00" + b"1.2\x00" + extra)
    return path


def test_sniff_part10_without_extension(tmp_path):
    assert sniff_file(make_part10(tmp_path / "IM0001")) is SniffResult.PART10


def test_sniff_rejects_text_and_missing(tmp_path):
    t = tmp_path / "a.dcm"
    t.write_text("hello, not dicom at all")
    assert sniff_file(t) is SniffResult.NOT_DICOM
    assert sniff_file(tmp_path / "missing") is SniffResult.UNREADABLE


def test_sniff_raw_explicit_vr(tmp_path):
    p = tmp_path / "raw"
    p.write_bytes(b"\x08\x00\x16\x00UI\x04\x00" + b"1.2\x00")
    assert sniff_file(p) is SniffResult.LIKELY_RAW


def test_import_summary_and_source_untouched(tmp_path):
    src = tmp_path / "src"
    (src / "sub").mkdir(parents=True)
    a = make_part10(src / "a")
    make_part10(src / "sub" / "b", b"x")
    (src / "notes.txt").write_text("nope")
    before = a.read_bytes()
    s = import_paths([src], tmp_path / "stage")
    assert s.discovered == 3
    assert s.part10 == 2 and s.not_dicom == 1 and s.valid_candidates == 2
    assert a.read_bytes() == before


def test_import_zip_and_zip_slip(tmp_path):
    good = tmp_path / "good.zip"
    with zipfile.ZipFile(good, "w") as zf:
        zf.writestr("x/IM1", b"\x00" * 128 + b"DICM" + b"\x08\x00\x16\x00UI\x00\x00")
    s = import_paths([good], tmp_path / "stage")
    assert s.part10 == 1

    evil = tmp_path / "evil.zip"
    with zipfile.ZipFile(evil, "w") as zf:
        zf.writestr("../escape.txt", b"x")
    s2 = import_paths([evil], tmp_path / "stage2")
    assert s2.discovered == 0 and s2.problems
    assert not (tmp_path / "escape.txt").exists()


def test_import_cancel(tmp_path):
    for i in range(5):
        make_part10(tmp_path / f"f{i}")
    ev = threading.Event()
    ev.set()
    s = import_paths([tmp_path], tmp_path / "stage", cancel=ev)
    assert s.cancelled and s.discovered == 0


def test_exact_duplicates(tmp_path):
    a = make_part10(tmp_path / "a")
    b = tmp_path / "b"
    b.write_bytes(a.read_bytes())
    make_part10(tmp_path / "c", b"different")
    groups = find_exact_duplicates([a, b, tmp_path / "c"])
    assert len(groups) == 1 and {p.name for p in groups[0]} == {"a", "b"}
    assert a.exists() and b.exists()  # nothing deleted


def test_settings_and_jobs():
    db = Database()
    db.set_setting("theme", "dark")
    assert db.get_setting("theme") == "dark" and db.get_setting("nope", 1) == 1
    jid = db.add_job("scan", {"x": 1})
    db.update_job(jid, status="running")
    assert db.recover_interrupted() == 1
    assert db.get_job(jid)["status"] == "queued"
    with pytest.raises(ValueError):
        db.update_job(jid, status="bogus")


def test_queue_done_failed_retry_cancel():
    db = Database()
    q = JobQueue(db)
    calls = {"n": 0}

    def flaky(params, cancel, progress):
        calls["n"] += 1
        progress(0.5)
        if calls["n"] == 1:
            raise RuntimeError("boom")

    def cancels(params, cancel, progress):
        cancel.set()

    q.register("flaky", flaky)
    q.register("cancels", cancels)
    j = q.submit("flaky")
    assert q.run_job(j) == "failed" and "boom" in db.get_job(j)["error"]
    q.retry(j)
    assert q.run_job(j) == "done" and db.get_job(j)["progress"] == 1.0
    assert q.run_job(q.submit("cancels")) == "cancelled"
    with pytest.raises(KeyError):
        q.submit("unknown")
