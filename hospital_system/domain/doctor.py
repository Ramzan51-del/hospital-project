from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True)
class Doctor:
    doctor_id: str
    name: str
    specialty: str
    availability: tuple[tuple[datetime, datetime], ...] = field(default_factory=tuple)

    def __post_init__(self):
        if not all(isinstance(value, str) and value.strip()
                   for value in (self.doctor_id, self.name, self.specialty)):
            raise ValueError("Doctor ID, name, and specialty are required.")
        try:
            object.__setattr__(self, "availability", tuple(tuple(window) for window in self.availability))
        except TypeError as exc:
            raise ValueError("Doctor availability must be a sequence of time windows.") from exc
        for window in self.availability:
            if len(window) != 2 or not all(isinstance(value, datetime) for value in window) or window[1] <= window[0]:
                raise ValueError("Doctor availability windows must contain valid start/end datetimes.")

    @property
    def id(self) -> str:
        return self.doctor_id

    def is_available(self, start: datetime, end: datetime) -> bool:
        return any(left <= start and end <= right for left, right in self.availability)
