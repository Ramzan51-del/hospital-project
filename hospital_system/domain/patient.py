from dataclasses import dataclass


@dataclass(frozen=True)
class Patient:
    patient_id: str
    name: str
    contact_information: str = ""

    def __post_init__(self):
        if not all(isinstance(value, str) and value.strip() for value in (self.patient_id, self.name)):
            raise ValueError("Patient ID and name are required.")
        if not isinstance(self.contact_information, str):
            raise ValueError("Patient contact information must be text.")

    @property
    def id(self) -> str:
        return self.patient_id
