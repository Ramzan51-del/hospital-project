from collections import defaultdict
from datetime import datetime
from hospital_system.domain.operation import OperationEntry


class OperationLog:
    """Append-only operation history; summaries are derived from entries."""

    def __init__(self, entries=()):
        self._entries = list(entries)

    @property
    def entries(self) -> tuple[OperationEntry, ...]:
        return tuple(self._entries)

    def record(self, operation_type: str, value: float, resulting_state: str, subject_id: str,
               occurred_at: datetime | None = None, value_unit: str = "records") -> OperationEntry:
        if not operation_type or not resulting_state or not subject_id:
            raise ValueError("Operation type, resulting state, and subject ID are required.")
        entry = OperationEntry(occurred_at or datetime.now(), operation_type, float(value),
                               resulting_state, subject_id, value_unit)
        self._entries.append(entry)
        return entry

    def totals_by_type(self) -> dict[str, dict[str, float | str]]:
        totals = {}
        for entry in self._entries:
            summary = totals.setdefault(entry.operation_type, {"value": 0.0, "unit": entry.value_unit})
            if summary["unit"] != entry.value_unit:
                raise ValueError(f"Operation {entry.operation_type!r} contains inconsistent value units.")
            summary["value"] += entry.value
        return totals

    def monthly_totals_by_type(self) -> dict[str, dict[str, dict[str, float | str]]]:
        totals = defaultdict(dict)
        for entry in self._entries:
            month = entry.occurred_at.strftime("%Y-%m")
            summary = totals[month].setdefault(entry.operation_type,
                                              {"value": 0.0, "unit": entry.value_unit})
            if summary["unit"] != entry.value_unit:
                raise ValueError(f"Operation {entry.operation_type!r} contains inconsistent value units.")
            summary["value"] += entry.value
        return {month: dict(sorted(entries.items())) for month, entries in sorted(totals.items())}
