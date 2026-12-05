from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class OperationEntry:
    occurred_at: datetime
    operation_type: str
    value: float
    resulting_state: str
    subject_id: str
    value_unit: str = "records"

    def __post_init__(self):
        if not isinstance(self.occurred_at, datetime):
            raise ValueError("Operation timestamp must be a datetime.")
        if not all(isinstance(value, str) and value.strip()
                   for value in (self.operation_type, self.resulting_state, self.subject_id, self.value_unit)):
            raise ValueError("Operation type, resulting state, subject ID, and value unit are required.")
        if isinstance(self.value, bool) or not isinstance(self.value, (int, float)) or self.value < 0:
            raise ValueError("Operation value must be a non-negative number.")
