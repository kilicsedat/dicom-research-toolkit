import pytest

pytest.importorskip("pydicom")

from synth import make_dicom  # noqa: E402

from dicomtk.conversion.images import ConversionError  # noqa: E402
from dicomtk.conversion.preview import load_image, render  # noqa: E402


def test_render_grayscale(tmp_path):
    make_dicom(tmp_path / "a.dcm", rows=12, cols=20)
    img = load_image(tmp_path / "a.dcm")
    arr = render(img)
    assert arr.shape == (12, 20) and arr.dtype.name == "uint8"
    assert img.frame_count == 1 and not img.is_color


def test_window_changes_output(tmp_path):
    make_dicom(tmp_path / "a.dcm")
    img = load_image(tmp_path / "a.dcm")
    assert (render(img, 0, (500, 100)) != render(img, 0, (2000, 4000))).any()


def test_multiframe_and_index_clamping(tmp_path):
    make_dicom(tmp_path / "m.dcm", frames=4)
    img = load_image(tmp_path / "m.dcm")
    assert img.frame_count == 4
    assert render(img, 99).shape == render(img, 3).shape


def test_non_dicom_raises_readable_error(tmp_path):
    (tmp_path / "x.dcm").write_text("junk")
    with pytest.raises(ConversionError):
        load_image(tmp_path / "x.dcm")
