from datetime import datetime, timedelta
from hospital_system.domain.appointment import APPOINTMENT_TYPES, Appointment
from hospital_system.domain.doctor import Doctor
from hospital_system.domain.exceptions import AppointmentError, InvalidAppointmentError, ResourceConflictError, ValidationError
from hospital_system.domain.patient import Patient
from hospital_system.domain.room import Room
from .validation import overlaps, validate_interval


class Scheduler:
    """Find the earliest feasible interval, minimizing patient wait time."""

    def __init__(self, step_minutes: int = 5):
        if isinstance(step_minutes, bool) or not isinstance(step_minutes, int) or step_minutes <= 0:
            raise ValueError("Scheduling step must be a positive whole number of minutes.")
        self.step_minutes = step_minutes

    def find_slot(self, patient: Patient, doctor: Doctor, rooms: list[Room],
                  appointments: list[Appointment], duration: timedelta,
                  earliest: datetime) -> tuple[datetime, datetime, Room]:
        if duration <= timedelta(0):
            raise AppointmentError("Duration must be positive.")
        candidates: list[tuple[datetime, datetime, Room]] = []
        for window_start, window_end in doctor.availability:
            cursor = max(window_start, earliest)
            while cursor + duration <= window_end:
                finish = cursor + duration
                room = next((r for r in rooms if r.is_available(cursor, finish)
                             and not any(a.status == "scheduled" and a.room.id == r.id
                                         and overlaps(cursor, finish, a.start, a.end)
                                         for a in appointments)), None)
                patient_free = not any(a.status == "scheduled" and a.patient.id == patient.id
                                       and overlaps(cursor, finish, a.start, a.end)
                                       for a in appointments)
                doctor_free = not any(a.status == "scheduled" and a.doctor.id == doctor.id
                                      and overlaps(cursor, finish, a.start, a.end)
                                      for a in appointments)
                if room and patient_free and doctor_free:
                    candidates.append((cursor, finish, room))
                    break
                cursor += timedelta(minutes=self.step_minutes)
        if not candidates:
            raise AppointmentError("No available doctor and room slot found.")
        return min(candidates, key=lambda slot: slot[0])

    def create(self, appointment_id: str, patient: Patient, doctor: Doctor, room: Room,
               start: datetime, end: datetime, appointments: list[Appointment],
               kind: str = "routine") -> Appointment:
        try:
            validate_interval(start, end)
        except (ValueError, ValidationError) as exc:
            raise InvalidAppointmentError(str(exc)) from exc
        if not doctor.is_available(start, end) or not room.is_available(start, end):
            raise AppointmentError("Doctor or room is unavailable for that interval.")
        for current in appointments:
            if current.status != "scheduled" or not overlaps(start, end, current.start, current.end):
                continue
            if current.doctor.id == doctor.id or current.room.id == room.id or current.patient.id == patient.id:
                raise ResourceConflictError("Patient, doctor, or room already has a conflicting appointment.")
        appointment_class = APPOINTMENT_TYPES.get(kind)
        if appointment_class is None:
            raise InvalidAppointmentError(f"Unknown appointment category: {kind}")
        appointment = appointment_class(appointment_id, patient, doctor, room, start, end)
        try:
            now = datetime.now(tz=start.tzinfo) if start.tzinfo else datetime.now()
            appointment.validate_booking(now)
            _ = appointment.duration
        except ValueError as exc:
            raise InvalidAppointmentError(str(exc)) from exc
        return appointment
