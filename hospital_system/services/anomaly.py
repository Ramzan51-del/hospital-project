from dataclasses import dataclass
from datetime import timedelta
from hospital_system.domain.appointment import Appointment


@dataclass(frozen=True)
class AnomalyRule:
    """Configurable thresholds for unusually long and frequent visits."""

    maximum_duration_minutes: int = 180
    lookback: timedelta = timedelta(hours=24)
    maximum_patient_visits: int = 4


class AnomalyDetector:
    def __init__(self, rule: AnomalyRule | None = None):
        self.rule = rule or AnomalyRule()

    def detect(self, appointments: list[Appointment]) -> list[dict[str, str]]:
        findings = []
        ordered = sorted(appointments, key=lambda item: item.start)
        for item in ordered:
            if item.duration_minutes > self.rule.maximum_duration_minutes:
                findings.append({"appointment_id": item.id, "reason": "Visit duration exceeds configured threshold."})
            window_count = sum(
                1 for other in ordered
                if other.patient.id == item.patient.id
                and item.start - self.rule.lookback <= other.start <= item.start
                and other.status == "scheduled"
            )
            if item.status == "scheduled" and window_count > self.rule.maximum_patient_visits:
                findings.append({"appointment_id": item.id, "reason": "Patient visit frequency exceeds configured threshold."})
        return findings
