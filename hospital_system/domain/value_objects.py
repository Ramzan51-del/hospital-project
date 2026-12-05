from dataclasses import dataclass


@dataclass(frozen=True, order=True)
class Duration:
    """Immutable whole-minute duration; arithmetic rejects unlike value types."""

    minutes: int

    def __post_init__(self):
        if isinstance(self.minutes, bool) or not isinstance(self.minutes, int) or self.minutes <= 0:
            raise ValueError("Duration must be a positive whole number of minutes.")

    def __add__(self, other):
        if not isinstance(other, Duration):
            return NotImplemented
        return Duration(self.minutes + other.minutes)

    def __sub__(self, other):
        if not isinstance(other, Duration):
            return NotImplemented
        return Duration(self.minutes - other.minutes)
