"""Anonymization profile: reusable, JSON-serialisable settings.

The default action table is a PRACTICAL SUBSET informed by DICOM PS3.15 Annex E.
It is NOT the complete Basic Application Level Confidentiality Profile and has not
been validated for conformance. Review and extend it for your own governance needs.

Actions per DICOM keyword:
  remove | empty | keep | replace:<text> | pseudonym_id | pseudonym_name
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

DEFAULT_ACTIONS: dict[str, str] = {
    "PatientName": "pseudonym_name",
    "PatientID": "pseudonym_id",
    "PatientBirthDate": "empty",
    "PatientBirthTime": "remove",
    "PatientBirthName": "remove",
    "PatientMotherBirthName": "remove",
    "PatientAddress": "remove",
    "PatientTelephoneNumbers": "remove",
    "OtherPatientIDs": "remove",
    "OtherPatientIDsSequence": "remove",
    "OtherPatientNames": "remove",
    "EthnicGroup": "remove",
    "Occupation": "remove",
    "PatientComments": "remove",
    "AdditionalPatientHistory": "remove",
    "MedicalRecordLocator": "remove",
    "IssuerOfPatientID": "remove",
    "AccessionNumber": "empty",
    "StudyID": "empty",
    "ReferringPhysicianName": "empty",
    "RequestingPhysician": "remove",
    "PerformingPhysicianName": "remove",
    "OperatorsName": "remove",
    "PhysiciansOfRecord": "remove",
    "NameOfPhysiciansReadingStudy": "remove",
    "ScheduledPerformingPhysicianName": "remove",
    "InstitutionName": "remove",
    "InstitutionAddress": "remove",
    "InstitutionalDepartmentName": "remove",
    "StationName": "remove",
    "DeviceSerialNumber": "remove",
    "ResponsiblePerson": "remove",
    "ResponsibleOrganization": "remove",
    "StudyComments": "remove",
    "ImageComments": "remove",
    "RequestAttributesSequence": "remove",
    "PatientSex": "keep",
    "PatientAge": "keep",
}

# Free-text descriptive tags: handled by `free_text_policy`.
FREE_TEXT_KEYWORDS = frozenset({
    "StudyDescription", "SeriesDescription", "ProtocolName", "DerivationDescription",
    "AdmittingDiagnosesDescription", "PerformedProcedureStepDescription",
    "RequestedProcedureDescription", "AcquisitionComments",
})

# UID elements that identify a class/syntax (not an instance) and must not be remapped.
KEEP_UID_KEYWORDS = frozenset({
    "TransferSyntaxUID", "ImplementationClassUID", "CodingSchemeUID",
    "ContextGroupExtensionCreatorUID", "ReferencedTransferSyntaxUID",
})


@dataclass
class AnonymizationProfile:
    name: str = "basic-research"
    secret: str = ""  # never saved to the profile file
    patient_id_prefix: str = "ANON"
    tag_actions: dict[str, str] = field(default_factory=dict)  # overrides DEFAULT_ACTIONS
    private_tags: str = "remove"      # remove | keep
    date_policy: str = "shift"        # shift | remove | keep
    max_shift_days: int = 365
    free_text_policy: str = "flag"    # keep | flag | remove

    def validate(self) -> None:
        if self.private_tags not in ("remove", "keep"):
            raise ValueError("private_tags must be 'remove' or 'keep'")
        if self.date_policy not in ("shift", "remove", "keep"):
            raise ValueError("date_policy must be 'shift', 'remove' or 'keep'")
        if self.free_text_policy not in ("keep", "flag", "remove"):
            raise ValueError("free_text_policy must be 'keep', 'flag' or 'remove'")
        if self.max_shift_days < 1:
            raise ValueError("max_shift_days must be >= 1")

    def to_json(self, path: Path) -> None:
        data = asdict(self)
        data.pop("secret", None)
        Path(path).write_text(json.dumps(data, indent=2), encoding="utf-8")

    @classmethod
    def from_json(cls, path: Path, secret: str = "") -> "AnonymizationProfile":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        data.pop("secret", None)
        prof = cls(**data, secret=secret)
        prof.validate()
        return prof
