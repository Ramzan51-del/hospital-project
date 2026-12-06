import json
from pathlib import Path

DEFAULT_CATALOG = {"source": "local educational sample", "as_of": "2026-12-04",
                   "visit_duration_minutes": {"routine": 30, "emergency": 30}}


class ReferenceDataService:
    """Read local appointment catalog with a safe built-in fallback."""

    def __init__(self, path: str | Path):
        self.path = Path(path)

    def load(self) -> dict:
        try:
            value = json.loads(self.path.read_text(encoding="utf-8"))
            durations = value["visit_duration_minutes"]
            if not isinstance(durations, dict) or any(not isinstance(v, int) or v <= 0 for v in durations.values()):
                raise ValueError("Invalid visit duration catalog")
            return value
        except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError):
            return dict(DEFAULT_CATALOG)
