from datetime import datetime
from typing import Protocol, runtime_checkable


@runtime_checkable
class Identifiable(Protocol):
    @property
    def id(self) -> str: ...


@runtime_checkable
class Schedulable(Protocol):
    def is_available(self, start: datetime, end: datetime) -> bool: ...
