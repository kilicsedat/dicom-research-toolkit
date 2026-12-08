import shutil

import pytest

pytest.importorskip("pydicom")

from pydicom.uid import generate_uid  # noqa: E402
from synth import make_dicom  # noqa: E402

from dicomtk.dicom.index import collect_records  # noqa: E402
from dicomtk.duplicate_detection.detect import duplicate_report  # noqa: E402
from dicomtk.profiling.profiler import apply_filters, build_frame, profile  # noqa: E402
from dicomtk.reporting.export import write_table  # noqa: E402
from dicomtk.validation.validator import validate_paths  # noqa: E402


def codes(findings):
    return {f.code for f in findings}


def test_validator_findings(tmp_path):
    study, series = generate_uid(), generate_uid()
    paths = [
        make_dicom(tmp_path / "1.dcm", study_uid=study, series_uid=series, instance_number=1).filename,
        make_dicom(tmp_path / "2.dcm", study_uid=study, series_uid=series, instance_number=2).filename,
        make_dicom(tmp_path / "4.dcm", study_uid=study, series_uid=series, instance_number=4).filename,
    ]
    bad = tmp_path / "bad.dcm"
    bad.write_text("junk")
    missing = make_dicom(tmp_path / "nosop.dcm", omit=("SOPInstanceUID",)).filename
    findings, _ = validate_paths([*map(__import__("pathlib").Path, paths), bad, missing])
    c = codes(findings)
    assert "READ_FAIL" in c
    assert "MISSING_SOPINSTANCEUID" in c
    assert "POSSIBLE_MISSING_INSTANCES" in c
    crit = {f.code for f in findings if f.severity == "critical"}
    assert {"READ_FAIL", "MISSING_SOPINSTANCEUID"} <= crit


def test_clean_dataset_has_no_critical(tmp_path):
    study, series = generate_uid(), generate_uid()
    ps = [make_dicom(tmp_path / f"{i}.dcm", study_uid=study, series_uid=series, instance_number=i).filename
          for i in (1, 2, 3)]
    findings, _ = validate_paths(map(__import__("pathlib").Path, ps))
    assert not [f for f in findings if f.severity == "critical"]


def test_duplicate_sop_uid_warning(tmp_path):
    sop = generate_uid()
    a = make_dicom(tmp_path / "a.dcm", sop_uid=sop).filename
    b = make_dicom(tmp_path / "b.dcm", sop_uid=sop, pixel_seed=5).filename
    findings, _ = validate_paths([__import__("pathlib").Path(a), __import__("pathlib").Path(b)])
    assert "DUPLICATE_SOP_INSTANCE_UID" in codes(findings)


def test_profile_counts_and_filter(tmp_path):
    s1, s2 = generate_uid(), generate_uid()
    make_dicom(tmp_path / "a.dcm", patient_id="P1", study_uid=s1, modality="CT")
    make_dicom(tmp_path / "b.dcm", patient_id="P1", study_uid=s1, modality="CT")
    make_dicom(tmp_path / "c.dcm", patient_id="P2", study_uid=s2, modality="MR", manufacturer="Other")
    records, errors = collect_records(sorted(tmp_path.glob("*.dcm")))
    assert not errors
    df = build_frame(records)
    t = profile(df)["totals"]
    assert t["files"] == 3 and t["patients"] == 2 and t["studies"] == 2
    assert profile(apply_filters(df, modality="MR"))["totals"]["files"] == 1
    assert "patient_key" in df.columns and "PatientID" not in df.columns


def test_duplicate_report_kinds_and_nothing_deleted(tmp_path):
    a = make_dicom(tmp_path / "a.dcm").filename
    shutil.copy(a, tmp_path / "copy.dcm")
    records, _ = collect_records(sorted(tmp_path.glob("*.dcm")))
    rows = duplicate_report(records)
    kinds = {r["kind"] for r in rows}
    assert {"exact_file", "same_sop_uid", "identical_pixels"} <= kinds
    assert len(list(tmp_path.glob("*.dcm"))) == 2


def test_report_export_formats(tmp_path):
    rows = [{"a": 1, "b": "x"}]
    for name in ("r.csv", "r.json", "r.xlsx"):
        assert write_table(rows, tmp_path / name).exists()
    with pytest.raises(ValueError):
        write_table(rows, tmp_path / "r.pdf")
