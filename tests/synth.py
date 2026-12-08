"""Synthetic DICOM generator for tests. Contains NO real patient data."""
from __future__ import annotations

from pathlib import Path

import numpy as np
from pydicom.dataset import FileDataset, FileMetaDataset
from pydicom.sequence import Sequence
from pydicom.dataset import Dataset
from pydicom.uid import CTImageStorage, ExplicitVRLittleEndian, generate_uid


def make_dicom(
    path: Path,
    *,
    patient_id: str = "PID001",
    patient_name: str = "Test^Synthetic",
    study_uid: str | None = None,
    series_uid: str | None = None,
    sop_uid: str | None = None,
    instance_number: int = 1,
    rows: int = 16,
    cols: int = 16,
    frames: int = 1,
    modality: str = "CT",
    study_date: str = "20200115",
    manufacturer: str = "SynthCorp",
    burned_in: str | None = None,
    ref_sop_uid: str | None = None,
    pixel_seed: int = 0,
    omit: tuple[str, ...] = (),
):
    """Write a small uncompressed explicit-VR Part 10 file and return its Dataset."""
    sop_uid = sop_uid or generate_uid()
    meta = FileMetaDataset()
    meta.MediaStorageSOPClassUID = CTImageStorage
    meta.MediaStorageSOPInstanceUID = sop_uid
    meta.TransferSyntaxUID = ExplicitVRLittleEndian
    meta.ImplementationClassUID = generate_uid()

    ds = FileDataset(str(path), {}, file_meta=meta, preamble=b"\0" * 128)
    ds.SOPClassUID = CTImageStorage
    ds.SOPInstanceUID = sop_uid
    ds.StudyInstanceUID = study_uid or generate_uid()
    ds.SeriesInstanceUID = series_uid or generate_uid()
    ds.PatientName = patient_name
    ds.PatientID = patient_id
    ds.PatientBirthDate = "19700101"
    ds.PatientSex = "F"
    ds.InstitutionName = "General Hospital"
    ds.ReferringPhysicianName = "Doe^Jane"
    ds.Modality = modality
    ds.Manufacturer = manufacturer
    ds.StudyDate = study_date
    ds.SeriesDate = study_date
    ds.AcquisitionDate = study_date
    ds.StudyDescription = "Synthetic study"
    ds.InstanceNumber = instance_number
    ds.add_new(0x00090010, "LO", "TESTCREATOR")
    ds.add_new(0x00091001, "LO", "SECRETVALUE")
    if burned_in:
        ds.BurnedInAnnotation = burned_in
    if ref_sop_uid:
        item = Dataset()
        item.ReferencedSOPClassUID = CTImageStorage
        item.ReferencedSOPInstanceUID = ref_sop_uid
        ds.ReferencedStudySequence = Sequence([item])

    ds.SamplesPerPixel = 1
    ds.PhotometricInterpretation = "MONOCHROME2"
    ds.Rows, ds.Columns = rows, cols
    ds.BitsAllocated, ds.BitsStored, ds.HighBit = 16, 16, 15
    ds.PixelRepresentation = 0
    ds.RescaleIntercept, ds.RescaleSlope = -1024, 1
    ds.WindowCenter, ds.WindowWidth = 40, 400
    ds.PixelSpacing = [0.5, 0.5]
    ds.SliceThickness = 1.0
    shape = (frames, rows, cols) if frames > 1 else (rows, cols)
    arr = np.random.default_rng(pixel_seed).integers(0, 4000, shape, dtype=np.uint16)
    if frames > 1:
        ds.NumberOfFrames = str(frames)
    ds.PixelData = arr.tobytes()

    for kw in omit:
        if kw in ds:
            delattr(ds, kw)
    path.parent.mkdir(parents=True, exist_ok=True)
    ds.save_as(str(path), enforce_file_format=True)
    return ds
