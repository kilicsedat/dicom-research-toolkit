import numpy as np
import pytest
from PIL import Image

pydicom = pytest.importorskip("pydicom")

from synth import make_dicom  # noqa: E402

from dicomtk.conversion.images import convert_file  # noqa: E402


def test_display_png_dimensions(tmp_path):
    make_dicom(tmp_path / "a.dcm", rows=20, cols=30)
    res = convert_file(tmp_path / "a.dcm", tmp_path / "out", "png", "display")
    assert res.status == "ok", res.message
    img = Image.open(res.outputs[0])
    assert img.size == (30, 20) and img.mode == "L"


def test_raw_png_preserves_values_and_writes_sidecar(tmp_path):
    make_dicom(tmp_path / "a.dcm", pixel_seed=3)
    res = convert_file(tmp_path / "a.dcm", tmp_path / "out", "png", "raw")
    assert res.status == "ok", res.message
    got = np.array(Image.open(res.outputs[0]))
    want = pydicom.dcmread(str(tmp_path / "a.dcm")).pixel_array
    assert got.dtype == np.uint16 and (got == want).all()
    assert (tmp_path / "out" / "a.raw.json").exists()


def test_multiframe_creates_one_file_per_frame(tmp_path):
    make_dicom(tmp_path / "m.dcm", frames=3)
    res = convert_file(tmp_path / "m.dcm", tmp_path / "out", "tiff", "display")
    assert res.status == "ok", res.message
    assert len(res.outputs) == 3


def test_jpeg_raw_refused_with_reason_and_no_overwrite(tmp_path):
    make_dicom(tmp_path / "a.dcm")
    res = convert_file(tmp_path / "a.dcm", tmp_path / "out", "jpeg", "raw")
    assert res.status == "error" and "JPEG" in res.message
    ok = convert_file(tmp_path / "a.dcm", tmp_path / "out", "png", "display")
    again = convert_file(tmp_path / "a.dcm", tmp_path / "out", "png", "display")
    assert ok.status == "ok" and again.status == "error" and "not overwritten" in again.message


def test_non_dicom_reports_error(tmp_path):
    (tmp_path / "x.dcm").write_text("junk")
    res = convert_file(tmp_path / "x.dcm", tmp_path / "out")
    assert res.status == "error"
