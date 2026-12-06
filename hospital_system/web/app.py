from datetime import date, datetime, time, timedelta
from pathlib import Path
from flask import Flask, flash, redirect, render_template, request, url_for
from hospital_system.domain.doctor import Doctor
from hospital_system.domain.exceptions import HospitalError
from hospital_system.domain.patient import Patient
from hospital_system.domain.room import Room
from hospital_system.hospital import Hospital
from hospital_system.storage.json_store import JsonStore


def create_app(hospital: Hospital | None = None) -> Flask:
    app = Flask(__name__)
    app.secret_key = "local-development-key"
    manager = hospital or Hospital(store=JsonStore(Path("data") / "hospital.json"))
    manager.load()
    app.config["HOSPITAL"] = manager

    @app.get("/")
    def index():
        return render_template("index.html", hospital=manager)

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if request.method == "POST":
            try:
                kind = request.form.get("kind", "patient")
                identifier = request.form["id"].strip()
                action = request.form.get("action")
                if action == "delete":
                    delete_methods = {"patient": manager.delete_patient,
                                      "doctor": manager.delete_doctor,
                                      "room": manager.delete_room}
                    delete_methods[kind](identifier)
                    flash(f"{kind.title()} deleted.", "success")
                    return redirect(url_for("index"))
                name = request.form.get("name", "").strip()
                if action == "update":
                    if kind == "patient":
                        manager.update_patient(identifier, name, request.form.get("contact", "").strip())
                    elif kind == "doctor":
                        manager.update_doctor(identifier, name, request.form["specialty"].strip(), _window_from_form())
                    elif kind == "room":
                        manager.update_room(identifier, request.form["room_type"].strip(), _window_from_form())
                    else:
                        raise ValueError("Choose patient, doctor, or room.")
                    flash(f"{kind.title()} updated.", "success")
                    return redirect(url_for("index"))
                elif kind == "patient":
                    manager.register_patient(Patient(identifier, name, request.form.get("contact", "").strip()))
                elif kind == "doctor":
                    windows = _window_from_form()
                    manager.add_doctor(Doctor(identifier, name, request.form["specialty"].strip(), windows))
                elif kind == "room":
                    manager.add_room(Room(identifier, request.form["room_type"].strip(), _window_from_form()))
                else:
                    raise ValueError("Choose patient, doctor, or room.")
                flash(f"{kind.title()} saved.", "success")
                return redirect(url_for("index"))
            except (HospitalError, KeyError, ValueError) as exc:
                flash(str(exc), "error")
        existing = None
        kind = request.args.get("kind", "patient")
        identifier = request.args.get("id")
        if identifier:
            collection = {"patient": manager.patients, "doctor": manager.doctors,
                          "room": manager.rooms}.get(kind, {})
            existing = collection.get(identifier)
        windows = getattr(existing, "availability", ()) if existing else ()
        availability_windows = "\n".join(
            f"{start.strftime('%Y-%m-%dT%H:%M')} | {end.strftime('%Y-%m-%dT%H:%M')}"
            for start, end in windows)
        return render_template("register.html", existing=existing, selected_kind=kind,
                               availability_windows=availability_windows)

    @app.route("/schedule", methods=["GET", "POST"])
    def schedule():
        if request.method == "POST":
            try:
                start = datetime.fromisoformat(request.form["start"])
                kind = request.form.get("kind", "routine")
                end_value = request.form.get("end", "").strip()
                if end_value:
                    end = datetime.fromisoformat(end_value)
                else:
                    duration = manager.reference_data.load()["visit_duration_minutes"].get(kind, 30)
                    end = start + timedelta(minutes=duration)
                appointment = manager.schedule(request.form["patient_id"], request.form["doctor_id"],
                                               start, end, request.form.get("room_id") or None, kind)
                flash(f"Appointment recorded: {appointment.id}", "success")
                return redirect(url_for("index"))
            except (HospitalError, KeyError, ValueError) as exc:
                flash(str(exc), "error")
        catalog = manager.reference_data.load()
        return render_template("schedule.html", hospital=manager, catalog=catalog)

    @app.route("/report", methods=["GET", "POST"])
    def report():
        if request.method == "POST":
            try:
                manager.cancel(request.form["appointment_id"])
                flash("Appointment cancelled.", "success")
            except (HospitalError, KeyError) as exc:
                flash(str(exc), "error")
        filters = {"start": request.args.get("start", ""), "end": request.args.get("end", ""),
                   "category": request.args.get("category", ""),
                   "minimum_minutes": request.args.get("minimum_minutes", ""),
                   "maximum_minutes": request.args.get("maximum_minutes", "")}
        try:
            start = datetime.combine(date.fromisoformat(filters["start"]), time.min) if filters["start"] else None
            end = datetime.combine(date.fromisoformat(filters["end"]), time.max) if filters["end"] else None
            appointments = manager.filter_appointments(
                start=start, end=end, category=filters["category"] or None,
                minimum_minutes=int(filters["minimum_minutes"]) if filters["minimum_minutes"] else None,
                maximum_minutes=int(filters["maximum_minutes"]) if filters["maximum_minutes"] else None)
            filter_error = None
        except (ValueError, HospitalError) as exc:
            appointments = []
            filter_error = str(exc)
        if filter_error:
            flash(filter_error, "error")
        filtered_active = sum(appointment.status == "scheduled" for appointment in appointments)
        return render_template("report.html", hospital=manager, appointments=appointments,
                               filters=filters, filtered_active=filtered_active)

    @app.get("/analytics")
    def analytics():
        return render_template("analytics.html", report=manager.report(), anomalies=manager.anomalies())

    return app


def _window_from_form():
    lines = request.form.get("availability_windows", "").strip()
    if lines:
        windows = []
        for line in lines.splitlines():
            parts = [part.strip() for part in line.split("|")]
            if len(parts) != 2:
                raise ValueError("Enter one start | end pair per availability line.")
            windows.append((datetime.fromisoformat(parts[0]), datetime.fromisoformat(parts[1])))
        return windows
    
    start = request.form.get("availability_start", "").strip()
    end = request.form.get("availability_end", "").strip()
    if not start and not end:
        return []
    if not start or not end:
        raise ValueError("Provide both availability start and end.")
    return [(datetime.fromisoformat(start), datetime.fromisoformat(end))]


if __name__ == "__main__":
    create_app().run(debug=True)
