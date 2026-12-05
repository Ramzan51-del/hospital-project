from datetime import datetime
from hospital_system.domain.exceptions import ValidationError


def validate_identity(identifier: str, name: str) -> None:
    if not identifier or not identifier.strip():
        raise ValidationError("ID must not be empty.")
    if not name or not name.strip():
        raise ValidationError("Name must not be empty.")


def validate_interval(start: datetime, end: datetime) -> None:
    if not isinstance(start, datetime) or not isinstance(end, datetime):
        raise ValidationError("Start and end must be datetimes.")
    if end <= start:
        raise ValidationError("Appointment end must be after start.")
    if (start.tzinfo is None) != (end.tzinfo is None):
        raise ValidationError("Start and end must use compatible time zones.")
    if (end - start).total_seconds() % 60:
        raise ValidationError("Appointment duration must use whole minutes.")


def overlaps(start: datetime, end: datetime, other_start: datetime, other_end: datetime) -> bool:
    return start < other_end and other_start < end
