from typing import Iterable, TypeVar
from datetime import datetime
from hospital_system.domain.exceptions import ValidationError
from hospital_system.domain.appointment import Appointment
from hospital_system.domain.doctor import Doctor
from hospital_system.domain.patient import Patient

T = TypeVar("T", Patient, Doctor)


class SearchService:
    def find_by_id(self, items: Iterable[T], identifier: str) -> T | None:
        return next((item for item in items if item.id.casefold() == identifier.casefold()), None)

    def find_by_name(self, items: Iterable[T], name: str) -> list[T]:
        needle = name.strip().casefold()
        return [item for item in items if needle in item.name.casefold()]

    def find_doctors_by_specialty(self, doctors: Iterable[Doctor], specialty: str) -> list[Doctor]:
        needle = specialty.strip().casefold()
        return [doctor for doctor in doctors if needle in doctor.specialty.casefold()]

    def filter_appointments(self, appointments: Iterable[Appointment],
                            start: datetime | None = None, end: datetime | None = None,
                            category: str | None = None, minimum_minutes: int | None = None,
                            maximum_minutes: int | None = None) -> list[Appointment]:
        if start and end and end < start:
            raise ValidationError("Search end date must not be before start date.")
        if minimum_minutes is not None and minimum_minutes < 0:
            raise ValidationError("Minimum duration cannot be negative.")
        if maximum_minutes is not None and maximum_minutes < 0:
            raise ValidationError("Maximum duration cannot be negative.")
        if minimum_minutes is not None and maximum_minutes is not None and minimum_minutes > maximum_minutes:
            raise ValidationError("Minimum duration must not exceed maximum duration.")
        wanted = category.casefold() if category else None
        return [a for a in appointments
                if (start is None or a.start >= start)
                and (end is None or a.end <= end)
                and (wanted is None or a.category.casefold() == wanted)
                and (minimum_minutes is None or a.duration_minutes >= minimum_minutes)
                and (maximum_minutes is None or a.duration_minutes <= maximum_minutes)]
