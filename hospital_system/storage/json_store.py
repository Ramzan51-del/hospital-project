import json
import os
import tempfile
from datetime import datetime
from pathlib import Path
from hospital_system.domain.appointment import APPOINTMENT_TYPES, Appointment
from hospital_system.domain.doctor import Doctor
from hospital_system.domain.operation import OperationEntry
from hospital_system.domain.patient import Patient
from hospital_system.domain.room import Room


class JsonStore:
    """Small JSON repository; missing or invalid files load as an empty dataset."""

    def __init__(self, path: str | Path):
        self.path = Path(path)

    def load(self) -> dict:
        try:
            with self.path.open("r", encoding="utf-8") as stream:
                data = json.load(stream)
            return data if isinstance(data, dict) else {}
        except (OSError, json.JSONDecodeError, UnicodeDecodeError):
            return {}

    def save(self, data: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp_name = None
        try:
            with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=self.path.parent,
                                             delete=False, suffix=".tmp") as stream:
                json.dump(data, stream, indent=2)
                temp_name = stream.name
            os.replace(temp_name, self.path)
        finally:
            if temp_name and os.path.exists(temp_name):
                os.unlink(temp_name)

    @staticmethod
    def to_dict(hospital) -> dict:
        def windows(resource):
            return [[start.isoformat(), end.isoformat()] for start, end in resource.availability]

        return {
            "patients": [vars(p).copy() for p in hospital.patients.values()],
            "doctors": [{"doctor_id": d.doctor_id, "name": d.name, "specialty": d.specialty,
                         "availability": windows(d)} for d in hospital.doctors.values()],
            "rooms": [{"room_id": r.room_id, "room_type": r.room_type,
                       "availability": windows(r)} for r in hospital.rooms.values()],
            "appointments": [{"appointment_id": a.id, "patient_id": a.patient.id,
                              "doctor_id": a.doctor.id, "room_id": a.room.id,
                              "start": a.start.isoformat(), "end": a.end.isoformat(),
                              "status": a.status, "created_at": a.created_at.isoformat(),
                              "category": a.category} for a in hospital.appointments.values()],
            "operations": [{"occurred_at": entry.occurred_at.isoformat(),
                            "operation_type": entry.operation_type, "value": entry.value,
                            "resulting_state": entry.resulting_state, "subject_id": entry.subject_id,
                            "value_unit": entry.value_unit}
                           for entry in hospital.operation_log.entries],
        }

    @staticmethod
    def from_dict(data: dict) -> dict:
        """Rebuild entities, skipping malformed records and dangling references."""
        entities = {key: {} for key in ("patients", "doctors", "rooms", "appointments")}
        entities["operations"] = []
        if not isinstance(data, dict):
            return entities

        def parse_windows(rows):
            return [(datetime.fromisoformat(start), datetime.fromisoformat(end))
                    for start, end in rows]

        for item in data.get("patients", []) if isinstance(data.get("patients", []), list) else []:
            try:
                obj = Patient(item["patient_id"], item["name"], item.get("contact_information", ""))
                entities["patients"][obj.id] = obj
            except (KeyError, TypeError, AttributeError):
                continue
        for item in data.get("doctors", []) if isinstance(data.get("doctors", []), list) else []:
            try:
                obj = Doctor(item["doctor_id"], item["name"], item["specialty"],
                             parse_windows(item.get("availability", [])))
                entities["doctors"][obj.id] = obj
            except (KeyError, TypeError, ValueError, AttributeError):
                continue
        for item in data.get("rooms", []) if isinstance(data.get("rooms", []), list) else []:
            try:
                obj = Room(item["room_id"], item["room_type"], parse_windows(item.get("availability", [])))
                entities["rooms"][obj.id] = obj
            except (KeyError, TypeError, ValueError, AttributeError):
                continue
        for item in data.get("appointments", []) if isinstance(data.get("appointments", []), list) else []:
            try:
                category = item.get("category", "routine")
                appointment_class = APPOINTMENT_TYPES[category]
                obj = appointment_class(item["appointment_id"], entities["patients"][item["patient_id"]],
                                        entities["doctors"][item["doctor_id"]], entities["rooms"][item["room_id"]],
                                        datetime.fromisoformat(item["start"]), datetime.fromisoformat(item["end"]),
                                        item.get("status", "scheduled"),
                                        datetime.fromisoformat(item["created_at"]) if item.get("created_at") else datetime.now())
                entities["appointments"][obj.id] = obj
            except (KeyError, TypeError, ValueError, AttributeError):
                continue
        operations = data.get("operations", [])
        if isinstance(operations, list):
            for item in operations:
                try:
                    entities["operations"].append(OperationEntry(
                        datetime.fromisoformat(item["occurred_at"]), item["operation_type"],
                        float(item["value"]), item["resulting_state"], item["subject_id"],
                        item.get("value_unit", "minutes" if item.get("operation_type") in
                                 {"schedule_appointment", "cancel_appointment"} else "records")))
                except (KeyError, TypeError, ValueError, AttributeError):
                    continue
        return entities

    @staticmethod
    def parse_datetime(value: str) -> datetime:
        return datetime.fromisoformat(value)
