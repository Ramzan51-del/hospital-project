from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from .doctor import Doctor
from .patient import Patient
from .room import Room
from .value_objects import Duration


@dataclass(frozen=True)
class Appointment(ABC):
    """Immutable visit record composed of patient, doctor, and room."""

    appointment_id: str
    patient: Patient
    doctor: Doctor
    room: Room
    start: datetime
    end: datetime
    status: str = "scheduled"
    created_at: datetime = field(default_factory=datetime.now)

    def __post_init__(self):
        if not isinstance(self.appointment_id, str) or not self.appointment_id.strip():
            raise ValueError("Appointment ID is required.")
        if not isinstance(self.patient, Patient) or not isinstance(self.doctor, Doctor) or not isinstance(self.room, Room):
            raise TypeError("Appointment requires a Patient, Doctor, and Room.")
        if not isinstance(self.start, datetime) or not isinstance(self.end, datetime) or self.end <= self.start:
            raise ValueError("Appointment start/end must be valid datetimes with end after start.")
        if (self.start.tzinfo is None) != (self.end.tzinfo is None):
            raise ValueError("Appointment start and end must use compatible time zones.")
        if (self.end - self.start).total_seconds() % 60:
            raise ValueError("Appointment duration must use whole minutes.")
        if self.status not in {"scheduled", "cancelled"}:
            raise ValueError("Appointment status must be scheduled or cancelled.")

    @property
    def id(self) -> str:
        return self.appointment_id

    @property
    def duration(self) -> Duration:
        seconds = (self.end - self.start).total_seconds()
        if seconds <= 0 or seconds % 60:
            raise ValueError("Appointment duration must be a positive whole number of minutes.")
        return Duration(int(seconds // 60))

    @property
    def duration_minutes(self) -> int:
        return self.duration.minutes

    @property
    @abstractmethod
    def category(self) -> str: ...

    @abstractmethod
    def validate_booking(self, now: datetime) -> None: ...


@dataclass(frozen=True)
class RoutineAppointment(Appointment):
    """Routine appointments require at least one hour of notice."""

    minimum_notice: timedelta = field(default=timedelta(hours=1), compare=False)

    @property
    def category(self) -> str:
        return "routine"

    def validate_booking(self, now: datetime) -> None:
        if self.start < now + self.minimum_notice:
            raise ValueError("Routine appointments require at least one hour of notice.")


@dataclass(frozen=True)
class EmergencyAppointment(Appointment):
    """Emergency appointments can be booked immediately."""

    @property
    def category(self) -> str:
        return "emergency"

    def validate_booking(self, now: datetime) -> None:
        if self.start < now:
            raise ValueError("Emergency appointment cannot start in the past.")


APPOINTMENT_TYPES = {"routine": RoutineAppointment, "emergency": EmergencyAppointment}
