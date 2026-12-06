import unittest
from datetime import datetime, timedelta
from hospital_system.hospital import Hospital
from hospital_system.web.app import create_app


class WebTests(unittest.TestCase):
    def setUp(self):
        self.hospital = Hospital()
        self.client = create_app(self.hospital).test_client()

    def test_pages_render(self):
        for route in ("/", "/register", "/schedule", "/report", "/analytics"):
            with self.subTest(route=route):
                self.assertEqual(self.client.get(route).status_code, 200)

    def test_register_and_update_patient(self):
        response = self.client.post("/register", data={"kind": "patient", "id": "p-web",
                                                        "name": "Web Patient", "contact": "email"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.hospital.patients["p-web"].name, "Web Patient")
        response = self.client.post("/register", data={"action": "update", "kind": "patient",
                                                        "id": "p-web", "name": "Updated Patient",
                                                        "contact": "phone"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.hospital.patients["p-web"].name, "Updated Patient")

    def test_resource_registration_schedule_and_cancel_routes(self):
        start = datetime.now().replace(second=0, microsecond=0) + timedelta(hours=3)
        end = start + timedelta(hours=1)
        start_text, end_text = start.isoformat(timespec="minutes"), end.isoformat(timespec="minutes")
        self.client.post("/register", data={"kind": "patient", "id": "p", "name": "Patient"})
        self.client.post("/register", data={"kind": "doctor", "id": "d", "name": "Doctor",
                                             "specialty": "General", "availability_start": start_text,
                                             "availability_end": end_text})
        self.client.post("/register", data={"kind": "room", "id": "r", "name": "Room",
                                             "room_type": "Exam", "availability_start": start_text,
                                             "availability_end": end_text})
        response = self.client.post("/schedule", data={"patient_id": "p", "doctor_id": "d",
                                                         "room_id": "r", "kind": "emergency",
                                                         "start": start_text,
                                                         "end": (start + timedelta(minutes=20)).isoformat(timespec="minutes")})
        self.assertEqual(response.status_code, 302)
        appointment = next(iter(self.hospital.appointments.values()))
        response = self.client.post("/report", data={"appointment_id": appointment.id})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.hospital.total_active_appointments, 0)

    def test_delete_resource_route(self):
        self.client.post("/register", data={"kind": "patient", "id": "p-delete", "name": "Temporary"})
        response = self.client.post("/register", data={"action": "delete", "kind": "patient", "id": "p-delete"})
        self.assertEqual(response.status_code, 302)
        self.assertNotIn("p-delete", self.hospital.patients)

    def test_multiple_availability_windows_are_accepted_and_shown_for_edit(self):
        windows = "2030-01-02T09:00 | 2030-01-02T12:00\n2030-01-02T13:00 | 2030-01-02T17:00"
        response = self.client.post("/register", data={"kind": "doctor", "id": "d-windows",
                                                        "name": "Window Doctor", "specialty": "General",
                                                        "availability_windows": windows})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(len(self.hospital.doctors["d-windows"].availability), 2)
        page = self.client.get("/register?kind=doctor&id=d-windows")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"2030-01-02T13:00", page.data)

    def test_report_filters_by_date_category_and_duration(self):
        start = datetime.now().replace(second=0, microsecond=0) + timedelta(hours=3)
        finish = start + timedelta(minutes=20)
        from hospital_system.domain.doctor import Doctor
        from hospital_system.domain.patient import Patient
        from hospital_system.domain.room import Room
        self.hospital.register_patient(Patient("p-filter", "Filter Patient"))
        self.hospital.add_doctor(Doctor("d-filter", "Filter Doctor", "General", [(start, finish + timedelta(minutes=10))]))
        self.hospital.add_room(Room("r-filter", "Exam", [(start, finish + timedelta(minutes=10))]))
        self.hospital.schedule("p-filter", "d-filter", start, finish, "r-filter", "emergency")
        query = (f"/report?start={start.date().isoformat()}&end={start.date().isoformat()}"
                 "&category=emergency&minimum_minutes=15&maximum_minutes=25")
        page = self.client.get(query)
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"1 active matching visit", page.data)
        self.assertIn(b"Filter Patient", page.data)
        empty = self.client.get(query.replace("category=emergency", "category=routine"))
        self.assertIn(b"0 active matching visits", empty.data)


if __name__ == "__main__":
    unittest.main()
