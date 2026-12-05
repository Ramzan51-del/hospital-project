import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import Mock

from hospital_system.domain.appointment import EmergencyAppointment, RoutineAppointment
from hospital_system.domain.doctor import Doctor
from hospital_system.domain.exceptions import AppointmentError, InvalidAppointmentError, ValidationError
from hospital_system.domain.patient import Patient
from hospital_system.domain.room import Room
from hospital_system.domain.value_objects import Duration
from hospital_system.hospital import Hospital
from hospital_system.services.anomaly import AnomalyDetector, AnomalyRule
from hospital_system.services.operation_log import OperationLog
from hospital_system.services.reference_data import ReferenceDataService
from hospital_system.services.scheduler import Scheduler
from hospital_system.storage.json_store import JsonStore


class HospitalTests(unittest.TestCase):
    def setUp(self):
        self.start = datetime(2030, 1, 2, 9)
        self.end = self.start + timedelta(hours=2)
        self.hospital = Hospital()
        self.patient = self.hospital.register_patient(Patient("p1", "Ari Example"))
        self.doctor = self.hospital.add_doctor(Doctor("d1", "Dr Example", "Cardiology", [(self.start, self.end)]))
        self.room = self.hospital.add_room(Room("r1", "Exam", [(self.start, self.end)]))

    def test_schedule_and_cancel_records_history(self):
        appointment = self.hospital.schedule("p1", "d1", self.start, self.start + timedelta(minutes=30), "r1")
        self.assertEqual(self.hospital.total_active_appointments, 1)
        self.hospital.cancel(appointment.id)
        self.assertEqual(self.hospital.total_active_appointments, 0)
        self.assertEqual([entry.operation_type for entry in self.hospital.operation_log.entries][-2:],
                         ["schedule_appointment", "cancel_appointment"])

    def test_conflicting_appointment_rejected_without_extra_history(self):
        self.hospital.schedule("p1", "d1", self.start, self.start + timedelta(minutes=30), "r1")
        before = len(self.hospital.operation_log.entries)
        with self.assertRaises(AppointmentError):
            self.hospital.schedule("p1", "d1", self.start, self.start + timedelta(minutes=30), "r1")
        self.assertEqual(len(self.hospital.operation_log.entries), before)

    def test_back_to_back_appointments_do_not_overlap(self):
        self.hospital.register_patient(Patient("p2", "Second Patient"))
        first_end = self.start + timedelta(minutes=30)
        self.hospital.schedule("p1", "d1", self.start, first_end, "r1")
        next_end = first_end + timedelta(minutes=30)
        self.hospital.schedule("p2", "d1", first_end, next_end, "r1", "emergency")
        self.assertEqual(self.hospital.total_active_appointments, 2)

    def test_automatic_room_selection_skips_unavailable_first_room(self):
        manager = Hospital()
        manager.register_patient(Patient("p", "Patient"))
        manager.add_doctor(Doctor("d", "Doctor", "General", [(self.start, self.end)]))
        manager.add_room(Room("r-busy", "Busy Room", [(self.end, self.end + timedelta(hours=1))]))
        manager.add_room(Room("r-free", "Free Room", [(self.start, self.end)]))
        appointment = manager.schedule("p", "d", self.start, self.start + timedelta(minutes=30))
        self.assertEqual(appointment.room.id, "r-free")

    def test_failed_resource_update_preserves_state_and_history(self):
        self.hospital.schedule("p1", "d1", self.start, self.start + timedelta(minutes=30), "r1")
        original_room = self.hospital.rooms["r1"]
        before = len(self.hospital.operation_log.entries)
        with self.assertRaises(ValidationError):
            self.hospital.update_room("r1", "Moved Exam Room", [(self.end, self.end + timedelta(hours=1))])
        self.assertIs(self.hospital.rooms["r1"], original_room)
        self.assertEqual(len(self.hospital.operation_log.entries), before)

    def test_delete_rejects_resources_in_appointment_history(self):
        self.hospital.schedule("p1", "d1", self.start, self.start + timedelta(minutes=30), "r1")
        with self.assertRaises(ValidationError):
            self.hospital.delete_patient("p1")
        self.hospital.register_patient(Patient("p2", "Unscheduled Patient"))
        before = len(self.hospital.operation_log.entries)
        self.hospital.delete_patient("p2")
        self.assertNotIn("p2", self.hospital.patients)
        self.assertEqual(self.hospital.operation_log.entries[-1].operation_type, "delete_patient")
        self.assertEqual(len(self.hospital.operation_log.entries), before + 1)

    def test_validation_search_and_read_only_collections(self):
        with self.assertRaises(ValidationError):
            self.hospital.register_patient(Patient("p1", "Duplicate"))
        self.assertEqual(self.hospital.find_patient("ari")[0].id, "p1")
        self.assertEqual(self.hospital.find_doctors("cardio")[0].id, "d1")
        with self.assertRaises(TypeError):
            self.hospital.patients["p2"] = Patient("p2", "Blocked")

    def test_injected_scheduler_is_used(self):
        scheduler = Mock()
        scheduler.find_slot.return_value = (self.start, self.start + timedelta(minutes=20), self.room)
        scheduler.create.return_value = RoutineAppointment(
            "appointment-1", self.patient, self.doctor, self.room, self.start + timedelta(hours=2),
            self.start + timedelta(hours=2, minutes=20))
        manager = Hospital(scheduler=scheduler)
        manager.register_patient(self.patient)
        manager.add_doctor(self.doctor)
        manager.add_room(self.room)
        result = manager.schedule_next_available("p1", "d1", self.start, Duration(20))
        self.assertEqual(result.id, "appointment-1")
        scheduler.find_slot.assert_called_once()

    def test_duration_is_immutable_and_math_checks_types(self):
        original = Duration(20)
        self.assertEqual(original + Duration(10), Duration(30))
        self.assertEqual(original - Duration(5), Duration(15))
        with self.assertRaises((TypeError, ValueError)):
            _ = original + timedelta(minutes=2)
        with self.assertRaises(ValueError):
            Duration(-1)
        with self.assertRaises(Exception):
            original.minutes = 40

    def test_polymorphic_appointment_rules_differ(self):
        soon = datetime.now().replace(second=0, microsecond=0) + timedelta(minutes=2)
        routine = RoutineAppointment("a", self.patient, self.doctor, self.room, soon, soon + timedelta(minutes=10))
        emergency = EmergencyAppointment("b", self.patient, self.doctor, self.room, soon,
                                         soon + timedelta(minutes=10))
        with self.assertRaises(ValueError):
            routine.validate_booking(datetime.now())
        emergency.validate_booking(datetime.now())
        self.assertNotEqual(routine.category, emergency.category)

    def test_iterative_monthly_summary_uses_history_entries(self):
        log = OperationLog()
        log.record("schedule_appointment", 10, "done", "x", datetime(2030, 1, 1), "minutes")
        log.record("schedule_appointment", 5, "done", "y", datetime(2030, 1, 20), "minutes")
        log.record("register_patient", 1, "done", "z", datetime(2030, 2, 1), "records")
        self.assertEqual(log.totals_by_type(), {
            "schedule_appointment": {"value": 15.0, "unit": "minutes"},
            "register_patient": {"value": 1.0, "unit": "records"},
        })
        self.assertEqual(log.monthly_totals_by_type(), {
            "2030-01": {"schedule_appointment": {"value": 15.0, "unit": "minutes"}},
            "2030-02": {"register_patient": {"value": 1.0, "unit": "records"}},
        })

    def test_search_filters_category_date_and_duration(self):
        item = self.hospital.schedule("p1", "d1", self.start, self.start + timedelta(minutes=30), "r1")
        result = self.hospital.filter_appointments(start=self.start, end=self.end,
                                                   category="ROUTINE", minimum_minutes=20, maximum_minutes=40)
        self.assertEqual([a.id for a in result], [item.id])
        self.assertEqual(self.hospital.filter_appointments(category="not-found"), [])
        with self.assertRaises(ValidationError):
            self.hospital.filter_appointments(minimum_minutes=40, maximum_minutes=10)

    def test_anomaly_detector_uses_configured_threshold(self):
        long_visit = self.hospital.schedule("p1", "d1", self.start, self.start + timedelta(minutes=30), "r1")
        detector = AnomalyDetector(AnomalyRule(maximum_duration_minutes=20))
        self.assertEqual(detector.detect([long_visit])[0]["appointment_id"], long_visit.id)

    def test_analytics_counts_categories_and_busiest_day(self):
        self.hospital.register_patient(Patient("p2", "Second Patient"))
        middle = self.start + timedelta(minutes=30)
        self.hospital.schedule("p1", "d1", self.start, middle, "r1")
        self.hospital.schedule("p2", "d1", middle, middle + timedelta(minutes=30), "r1", "emergency")
        report = self.hospital.report()
        self.assertEqual(report["appointments_by_category"], {"emergency": 1, "routine": 1})
        self.assertEqual(report["busiest_day"], ("2030-01-02", 2))
        self.assertEqual(report["operation_values_by_type"]["schedule_appointment"],
                         {"value": 60.0, "unit": "minutes"})
        self.assertEqual(report["operation_values_by_type"]["register_patient"],
                         {"value": 2.0, "unit": "records"})

    def test_scheduler_finds_slots_in_multiple_availability_windows(self):
        second_start = self.start + timedelta(hours=4)
        second_end = second_start + timedelta(hours=1)
        patient = Patient("p", "Test Patient")
        doctor = Doctor("d", "Test Doctor", "General", [(self.start, self.end), (second_start, second_end)])
        room = Room("r", "Exam", [(self.start, self.end), (second_start, second_end)])
        slot = Scheduler().find_slot(patient, doctor, [room], [], timedelta(minutes=20), second_start)
        self.assertEqual(slot, (second_start, second_start + timedelta(minutes=20), room))

    def test_scheduler_step_is_configurable(self):
        scheduler = Scheduler(step_minutes=10)
        patient = Patient("p", "Test Patient")
        window_start = self.start + timedelta(minutes=3)
        doctor = Doctor("d", "Test Doctor", "General", [(window_start, self.end)])
        room = Room("r", "Exam", [(window_start, self.end)])
        slot = scheduler.find_slot(patient, doctor, [room], [], timedelta(minutes=20), self.start)
        self.assertEqual(slot[0], window_start)
        with self.assertRaises(ValueError):
            Scheduler(step_minutes=0)

    def test_reference_catalog_has_safe_fallback(self):
        with tempfile.TemporaryDirectory() as folder:
            catalog = ReferenceDataService(Path(folder) / "missing.json").load()
            self.assertEqual(catalog["visit_duration_minutes"]["routine"], 30)

    def test_json_round_trip_missing_and_corrupt_files(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "hospital.json"
            source = Hospital(store=JsonStore(path))
            source.register_patient(Patient("p", "Test Patient"))
            second_window = (self.start + timedelta(hours=4), self.start + timedelta(hours=5))
            source.add_doctor(Doctor("d", "Test Doctor", "General", [(self.start, self.end), second_window]))
            source.add_room(Room("r", "Exam", [(self.start, self.end), second_window]))
            source.schedule("p", "d", self.start, self.start + timedelta(minutes=15), "r", "emergency")
            loaded = Hospital(store=JsonStore(path))
            loaded.load()
            self.assertEqual(loaded.total_active_appointments, 1)
            self.assertEqual(len(loaded.doctors["d"].availability), 2)
            self.assertEqual(len(loaded.rooms["r"].availability), 2)
            self.assertIsInstance(next(iter(loaded.appointments.values())), EmergencyAppointment)
            self.assertEqual(len(loaded.operation_log.entries), 4)
            self.assertEqual(loaded.operation_log.entries[-1].value_unit, "minutes")
            missing = JsonStore(Path(folder) / "absent.json")
            self.assertEqual(missing.load(), {})
            path.write_text("not valid JSON", encoding="utf-8")
            self.assertEqual(JsonStore(path).load(), {})


if __name__ == "__main__":
    unittest.main()
