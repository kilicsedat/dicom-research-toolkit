import pytest

pytest.importorskip("pydicom")

from synth import make_dicom  # noqa: E402

from dicomtk.dicom.reader import ReadError, read_dicom  # noqa: E402
from dicomtk.metadata.extract import flatten, key_summary, search  # noqa: E402


def test_read_rejects_text_file(tmp_path):
    p = tmp_path / "x.dcm"
    p.write_text("not dicom")
    with pytest.raises(ReadError):
        read_dicom(p)


def test_key_summary_and_sensitive_flags(tmp_path):
    make_dicom(tmp_path / "a.dcm")
    ds = read_dicom(tmp_path / "a.dcm")
    summary = key_summary(ds)
    assert summary["Modality"] == "CT"
    assert summary["TransferSyntaxUID"] == "1.2.840.10008.1.2.1"
    rows = flatten(ds)
    name_row = next(r for r in rows if r.keyword == "PatientName")
    assert name_row.sensitive and name_row.tag == "(0010,0010)" and name_row.vr == "PN"
    assert any(r.keyword == "Private" and r.sensitive for r in rows)


def test_nested_sequence_and_search(tmp_path):
    first = make_dicom(tmp_path / "a.dcm")
    make_dicom(tmp_path / "b.dcm", ref_sop_uid=str(first.SOPInstanceUID))
    rows = flatten(read_dicom(tmp_path / "b.dcm"))
    nested = [r for r in rows if r.depth == 1]
    assert nested and "[0]" in nested[0].path
    assert search(rows, "(0010,0010)")
    assert search(rows, "modality")
    assert search(rows, "SynthCorp")
    assert not search(rows, "zzz-not-present")
