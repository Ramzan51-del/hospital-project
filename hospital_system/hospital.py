from dataclasses import replace
from datetime import datetime, timedelta
from types import MappingProxyType
from uuid import uuid4
from hospital_system.domain.appointment import Appointment
from hospital_system.domain.doctor import Doctor
from hospital_system.domain.exceptions import AppointmentError, ResourceNotFoundError, ValidationError
from hospital_system.domain.patient import Patient
from hospital_system.domain.room import Room
from hospital_system.domain.value_objects import Duration
from hospital_system.services.analytics import AnalyticsService
from hospital_system.services.anomaly import AnomalyDetector
from hospital_system.services.operation_log import OperationLog
from hospital_system.services.reference_data import ReferenceDataService
from hospital_system.services.scheduler import Scheduler
from hospital_system.services.search import SearchService
from hospital_system.storage.json_store import JsonStore


class Hospital:
    """Coordinates domain state through injected algorithms, history and storage."""

    def __init__(self, scheduler=None, search=None, analytics=None, store: JsonStore | None = None,
                 operation_log=None, anomaly_detector=None, reference_data=None):
        self.scheduler = scheduler if scheduler is not None else Scheduler()
        self.search = search if search is not None else SearchService()
        self.analytics = analytics if analytics is not None else AnalyticsService()
        self.store = store
        self.operation_log = operation_log if operation_log is not None else OperationLog()
        self.anomaly_detector = anomaly_detector if anomaly_detector is not None else AnomalyDetector()
        self.reference_data = reference_data if reference_data is not None else ReferenceDataService("data/appointment_catalog.json")
        self._patients: dict[str, Patient] = {}
        self._doctors: dict[str, Doctor] = {}
        self._rooms: dict[str, Room] = {}
        self._appointments: dict[str, Appointment] = {}

    @property
    def patients(self):
        return MappingProxyType(self._patients)

    @property
    def doctors(self):
        return MappingProxyType(self._doctors)

    @property
    def rooms(self):
        return MappingProxyType(self._rooms)

    @property
    def appointments(self):
        return MappingProxyType(self._appointments)

    @property
    def total_active_appointments(self) -> int:
        return sum(a.status == "scheduled" for a in self._appointments.values())

    def register_patient(self, patient: Patient) -> Patient:
        self._unique(self._patients, patient.id, "patient")
        self._patients[patient.id] = patient
        self._record("register_patient", 1, "registered", patient.id)
        self._save()
        return patient

    def add_doctor(self, doctor: Doctor) -> Doctor:
        self._unique(self._doctors, doctor.id, "doctor")
        self._doctors[doctor.id] = doctor
        self._record("add_doctor", 1, "registered", doctor.id)
        self._save()
        return doctor

    def add_room(self, room: Room) -> Room:
        self._unique(self._rooms, room.id, "room")
        self._rooms[room.id] = room
        self._record("add_room", 1, "registered", room.id)
        self._save()
        return room

    def update_patient(self, patient_id: str, name: str, contact_information: str) -> Patient:
        old = self._get(self._patients, patient_id, "patient")
        updated = Patient(old.id, name, contact_information)
        self._patients[patient_id] = updated
        for key, appointment in tuple(self._appointments.items()):
            if appointment.patient.id == patient_id:
                self._appointments[key] = replace(appointment, patient=updated)
        self._record("update_patient", 1, "updated", patient_id)
        self._save()
        return updated

    def update_doctor(self, doctor_id: str, name: str, specialty: str,
                      availability: tuple = ()) -> Doctor:
        self._get(self._doctors, doctor_id, "doctor")
        updated = Doctor(doctor_id, name, specialty, availability)
        for appointment in self._appointments.values():
            if appointment.status == "scheduled" and appointment.doctor.id == doctor_id and not updated.is_available(appointment.start, appointment.end):
                raise ValidationError("New doctor availability would invalidate a scheduled appointment.")
        self._doctors[doctor_id] = updated
        for key, appointment in tuple(self._appointments.items()):
            if appointment.doctor.id == doctor_id:
                self._appointments[key] = replace(appointment, doctor=updated)
        self._record("update_doctor", 1, "updated", doctor_id)
        self._save()
        return updated

    def update_room(self, room_id: str, room_type: str, availability: tuple = ()) -> Room:
        self._get(self._rooms, room_id, "room")
        updated = Room(room_id, room_type, availability)
        for appointment in self._appointments.values():
            if appointment.status == "scheduled" and appointment.room.id == room_id and not updated.is_available(appointment.start, appointment.end):
                raise ValidationError("New room availability would invalidate a scheduled appointment.")
        self._rooms[room_id] = updated
        for key, appointment in tuple(self._appointments.items()):
            if appointment.room.id == room_id:
                self._appointments[key] = replace(appointment, room=updated)
        self._record("update_room", 1, "updated", room_id)
        self._save()
        return updated

    def delete_patient(self, patient_id: str) -> None:
        self._ensure_unreferenced("patient", patient_id)
        self._patients.pop(patient_id)
        self._record("delete_patient", 1, "deleted", patient_id)
        self._save()

    def delete_doctor(self, doctor_id: str) -> None:
        self._ensure_unreferenced("doctor", doctor_id)
        self._doctors.pop(doctor_id)
        self._record("delete_doctor", 1, "deleted", doctor_id)
        self._save()

    def delete_room(self, room_id: str) -> None:
        self._ensure_unreferenced("room", room_id)
        self._rooms.pop(room_id)
        self._record("delete_room", 1, "deleted", room_id)
        self._save()

    def _ensure_unreferenced(self, resource_type: str, identifier: str) -> None:
        collection = {"patient": self._patients, "doctor": self._doctors,
                      "room": self._rooms}[resource_type]
        self._get(collection, identifier, resource_type)
        references = {
            "patient": lambda appointment: appointment.patient.id == identifier,
            "doctor": lambda appointment: appointment.doctor.id == identifier,
            "room": lambda appointment: appointment.room.id == identifier,
        }[resource_type]
        if any(references(appointment) for appointment in self._appointments.values()):
            raise ValidationError(f"Cannot delete {resource_type} {identifier!r}; appointment history references it.")

    @staticmethod
    def _unique(collection, identifier, label):
        if identifier in collection:
            raise ValidationError(f"A {label} with ID {identifier!r} already exists.")

    def schedule(self, patient_id: str, doctor_id: str, start: datetime, end: datetime,
                 room_id: str | None = None, kind: str = "routine") -> Appointment:
        patient = self._get(self._patients, patient_id, "patient")
        doctor = self._get(self._doctors, doctor_id, "doctor")
        rooms = [self._get(self._rooms, room_id, "room")] if room_id else list(self._rooms.values())
        if room_id:
            room = rooms[0]
        else:
            room = next((candidate for candidate in rooms
                         if candidate.is_available(start, end)
                         and not any(existing.status == "scheduled" and existing.room.id == candidate.id
                                     and existing.start < end and start < existing.end
                                     for existing in self._appointments.values())), None)
            if room is None:
                raise AppointmentError("No room is available for the requested appointment time.")
        appointment = self.scheduler.create(str(uuid4()), patient, doctor, room, start, end,
                                             list(self._appointments.values()), kind)
        self._appointments[appointment.id] = appointment
        self._record("schedule_appointment", appointment.duration_minutes,
                     f"{appointment.status}:{appointment.category}", appointment.id, "minutes")
        self._save()
        return appointment

    def schedule_next_available(self, patient_id: str, doctor_id: str, earliest: datetime,
                                 duration: timedelta | Duration, kind: str = "routine") -> Appointment:
        patient = self._get(self._patients, patient_id, "patient")
        doctor = self._get(self._doctors, doctor_id, "doctor")
        duration_delta = timedelta(minutes=duration.minutes) if isinstance(duration, Duration) else duration
        start, end, room = self.scheduler.find_slot(patient, doctor, list(self._rooms.values()),
                                                     list(self._appointments.values()), duration_delta, earliest)
        appointment = self.scheduler.create(str(uuid4()), patient, doctor, room, start, end,
                                             list(self._appointments.values()), kind)
        self._appointments[appointment.id] = appointment
        self._record("schedule_appointment", appointment.duration_minutes,
                     f"{appointment.status}:{appointment.category}", appointment.id, "minutes")
        self._save()
        return appointment

    def cancel(self, appointment_id: str) -> None:
        appointment = self._get(self._appointments, appointment_id, "appointment")
        if appointment.status != "scheduled":
            raise ValidationError("Only scheduled appointments can be cancelled.")
        self._appointments[appointment_id] = replace(appointment, status="cancelled")
        self._record("cancel_appointment", appointment.duration_minutes, "cancelled", appointment_id, "minutes")
        self._save()

    def find_patient(self, query: str):
        by_id = self.search.find_by_id(self._patients.values(), query)
        return [by_id] if by_id else self.search.find_by_name(self._patients.values(), query)

    def find_doctors(self, query: str):
        by_id = self.search.find_by_id(self._doctors.values(), query)
        return [by_id] if by_id else (self.search.find_by_name(self._doctors.values(), query)
                                      or self.search.find_doctors_by_specialty(self._doctors.values(), query))

    def filter_appointments(self, **criteria):
        return self.search.filter_appointments(self._appointments.values(), **criteria)

    def report(self, start: datetime | None = None, end: datetime | None = None) -> dict:
        return self.analytics.report(list(self._appointments.values()), list(self._rooms.values()),
                                    start, end, self.operation_log.entries)

    def anomalies(self) -> list[dict[str, str]]:
        return self.anomaly_detector.detect(list(self._appointments.values()))

    def _record(self, operation_type, value, state, subject_id, value_unit="records"):
        self.operation_log.record(operation_type, value, state, subject_id, value_unit=value_unit)

    def _save(self):
        if self.store:
            self.store.save(JsonStore.to_dict(self))

    @staticmethod
    def _get(collection, key, label):
        try:
            return collection[key]
        except KeyError as exc:
            raise ResourceNotFoundError(f"Unknown {label} ID: {key}") from exc

    def load(self) -> None:
        if not self.store:
            return
        data = JsonStore.from_dict(self.store.load())
        self._patients = data["patients"]
        self._doctors = data["doctors"]
        self._rooms = data["rooms"]
        self._appointments = data["appointments"]
        self.operation_log = OperationLog(data["operations"])
