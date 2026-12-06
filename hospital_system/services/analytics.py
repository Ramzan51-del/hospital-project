from collections import Counter
from datetime import datetime
from hospital_system.domain.appointment import Appointment
from hospital_system.domain.room import Room
from hospital_system.services.operation_log import OperationLog


class AnalyticsService:
    def report(self, appointments: list[Appointment], rooms: list[Room],
               period_start: datetime | None = None, period_end: datetime | None = None,
               operation_history=()) -> dict:
        active = [a for a in appointments if a.status == "scheduled"
                  and (period_start is None or a.start >= period_start)
                  and (period_end is None or a.end <= period_end)]
        workloads = Counter(a.doctor.name for a in active)
        categories = Counter(a.category for a in active)
        daily_counts = Counter(a.start.date().isoformat() for a in active)
        average_duration = sum(a.duration_minutes for a in active) / len(active) if active else 0.0
        total_minutes = sum((end - start).total_seconds() / 60
                            for room in rooms for start, end in room.availability)
        occupied_minutes = sum(a.duration_minutes for a in active)
        # Group the history by operation type so counts and minutes are never added together.
        operation_log = OperationLog(operation_history)
        top_doctors = sorted(workloads.items(), key=lambda row: (-row[1], row[0]))[:3]
        busiest_day = sorted(daily_counts.items(), key=lambda row: (-row[1], row[0]))[:1]
        return {
            "active_appointments": len(active),
            "doctor_workload": dict(workloads),
            "average_visit_duration_minutes": round(average_duration, 2),
            "occupancy_rate": round(occupied_minutes / total_minutes, 4) if total_minutes else 0.0,
            "operation_values_by_type": operation_log.totals_by_type(),
            "monthly_operation_values_by_type": operation_log.monthly_totals_by_type(),
            "top_doctors": top_doctors,
            "appointments_by_category": dict(sorted(categories.items())),
            "busiest_day": busiest_day[0] if busiest_day else None,
        }
