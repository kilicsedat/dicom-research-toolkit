import pytest

pydicom = pytest.importorskip("pydicom")

from pydicom.uid import generate_uid  # noqa: E402
from synth import make_dicom  # noqa: E402

from dicomtk.anonymization.profile import AnonymizationProfile  # noqa: E402
from dicomtk.anonymization.runner import anonymize_paths  # noqa: E402

SECRET = "s" * 32


def _profile(**kw):
    return AnonymizationProfile(secret=SECRET, **kw)


@pytest.fixture
def two_instances(tmp_path):
    src = tmp_path / "src"
    study, series = generate_uid(), generate_uid()
    a = make_dicom(src / "a.dcm", study_uid=study, series_uid=series, instance_number=1)
    b = make_dicom(src / "b.dcm", study_uid=study, series_uid=series, instance_number=2,
                   ref_sop_uid=str(a.SOPInstanceUID), pixel_seed=1)
    return src, a, b


def _run(src, out, **kw):
    return anonymize_paths([src / "a.dcm", src / "b.dcm"], out, _profile(**kw), source_roots=[src])


def _load_all(out):
    return [pydicom.dcmread(str(p)) for p in sorted(out.rglob("*.dcm"))]


def test_outputs_parse_and_relationships_preserved(tmp_path, two_instances):
    src, a, b = two_instances
    res = _run(src, tmp_path / "out")
    assert res.ok_count == 2 and res.error_count == 0
    d1, d2 = sorted(_load_all(tmp_path / "out"), key=lambda d: d.InstanceNumber)

    assert d1.StudyInstanceUID == d2.StudyInstanceUID != a.StudyInstanceUID
    assert d1.SeriesInstanceUID == d2.SeriesInstanceUID != a.SeriesInstanceUID
    assert d1.SOPInstanceUID != d2.SOPInstanceUID
    assert d1.SOPInstanceUID != a.SOPInstanceUID
    assert d1.PatientID == d2.PatientID and d1.PatientID.startswith("ANON-")
    assert d1.PatientName == d1.PatientID
    # nested sequence reference follows the same mapping as the top-level UID
    assert d2.ReferencedStudySequence[0].ReferencedSOPInstanceUID == d1.SOPInstanceUID
    assert d1.file_meta.MediaStorageSOPInstanceUID == d1.SOPInstanceUID
    assert d1.PatientIdentityRemoved == "YES"
    assert d1.SOPClassUID == a.SOPClassUID  # class UIDs are not remapped


def test_identifiers_gone_from_bytes_and_private_removed(tmp_path, two_instances):
    src, _, _ = two_instances
    _run(src, tmp_path / "out")
    for p in (tmp_path / "out").rglob("*.dcm"):
        raw = p.read_bytes()
        for needle in (b"Test^Synthetic", b"PID001", b"SECRETVALUE", b"General Hospital", b"Doe^Jane"):
            assert needle not in raw
    d = _load_all(tmp_path / "out")[0]
    assert (0x0009, 0x1001) not in d


def test_dates_shifted_consistently(tmp_path, two_instances):
    src, _, _ = two_instances
    _run(src, tmp_path / "out")
    d1, d2 = _load_all(tmp_path / "out")
    assert d1.StudyDate == d2.StudyDate == d1.SeriesDate == d1.AcquisitionDate
    assert d1.StudyDate != "20200115"
    assert d1.PatientBirthDate == ""


def test_deterministic_across_runs(tmp_path, two_instances):
    src, _, _ = two_instances
    _run(src, tmp_path / "o1")
    _run(src, tmp_path / "o2")
    ids1 = sorted(d.SOPInstanceUID for d in _load_all(tmp_path / "o1"))
    ids2 = sorted(d.SOPInstanceUID for d in _load_all(tmp_path / "o2"))
    assert ids1 == ids2


def test_source_untouched_and_output_inside_source_refused(tmp_path, two_instances):
    src, _, _ = two_instances
    before = {p.name: p.read_bytes() for p in src.glob("*.dcm")}
    _run(src, tmp_path / "out")
    assert before == {p.name: p.read_bytes() for p in src.glob("*.dcm")}
    with pytest.raises(ValueError):
        _run(src, src / "out")


def test_existing_output_not_overwritten(tmp_path, two_instances):
    src, _, _ = two_instances
    _run(src, tmp_path / "out")
    second = _run(src, tmp_path / "out")
    assert second.error_count == 2 and all("not overwritten" in o.message for o in second.outcomes)


def test_burned_in_flagged_and_audit_has_no_values(tmp_path):
    src = tmp_path / "src"
    make_dicom(src / "us.dcm", modality="US", burned_in="YES")
    res = anonymize_paths([src / "us.dcm"], tmp_path / "out", _profile(), source_roots=[src])
    assert res.outcomes[0].burned_in_reasons
    for row in res.audit_rows:
        assert set(row) == {"file_id", "tag", "keyword", "action", "depth"}
        assert "Test^Synthetic" not in str(row.values())


def test_short_secret_rejected(tmp_path):
    src = tmp_path / "src"
    make_dicom(src / "a.dcm")
    with pytest.raises(ValueError):
        anonymize_paths([src / "a.dcm"], tmp_path / "out", AnonymizationProfile(secret="short"), [src])


def test_profile_json_roundtrip_excludes_secret(tmp_path):
    prof = _profile(date_policy="remove", free_text_policy="remove")
    prof.to_json(tmp_path / "p.json")
    assert SECRET not in (tmp_path / "p.json").read_text()
    loaded = AnonymizationProfile.from_json(tmp_path / "p.json", secret=SECRET)
    assert loaded.date_policy == "remove" and loaded.free_text_policy == "remove"
