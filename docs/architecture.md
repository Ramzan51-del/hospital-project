# Architecture and design notes

## Responsibilities

- `domain/` contains immutable patient, doctor, and room records; appointment records; contracts; exceptions; operation entries; and `Duration`.
- `services/` contains scheduling, validation, search/filtering, analytics, operation history, anomaly rules, and local reference-data loading.
- `hospital_system/hospital.py` coordinates associations and receives its services and JSON store through constructor injection. Its collections are read-only mapping views; domain entities are frozen records. Changes flow through coordinator methods.
- `storage/json_store.py` owns JSON conversion and file I/O. It stores dates as ISO strings, references by IDs, appointment category, and operation history. Reads tolerate missing/corrupt files and skip malformed records. Writes use a temporary file and atomic replacement.
- `web/` is a small Flask adapter with overview, register/update, schedule, report/cancel, and analytics screens.
- `tests/` contains unit tests, including a mocked scheduler.

## Object model and polymorphism

`Appointment` composes one `Patient`, `Doctor`, and `Room`; those classes do not inherit from one another. `Appointment` is an abstract base for `RoutineAppointment` and `EmergencyAppointment`. Routine visits require one hour of notice, while emergency appointments can be booked immediately. The scheduler constructs the selected appointment class and invokes `validate_booking` polymorphically. Both types still require valid doctor and room availability and reject resource conflicts.

`Identifiable` and `Schedulable` are structural protocols. `Duration` is an immutable whole-minute value object. It supports addition, subtraction, and equality with other `Duration` values; construction rejects non-positive or fractional units and mixed-type arithmetic is rejected.

## Algorithms and rules

The scheduler scans each doctor availability window in configurable increments (five minutes by default) and selects the earliest feasible start. Every candidate is checked against patient, doctor, room availability, and scheduled appointment conflicts. The step can be set when constructing `Scheduler`; a coarse step can miss feasible starts between increments.

Search can filter appointment records by inclusive start/end range, case-insensitive category, and inclusive duration bounds. Invalid duration ranges fail with a validation error; no matches return an empty list.

The analytics report rebuilds operation totals grouped by operation type, with each value labeled as `records` or `minutes`; it never adds those unlike units together. Monthly buckets are grouped by local calendar month and operation type. Doctor workload counts active appointments; average visit duration is the arithmetic mean in minutes rounded to two decimals. It also reports appointment counts by category and the busiest day. Occupancy is scheduled appointment minutes divided by the sum of room availability minutes, rounded to four decimals (bounded availability windows are expected not to overlap).

Anomaly rules are configurable. The default detector flags an appointment longer than 180 minutes or a patient's scheduled appointment count above four within the preceding 24 hours. These rules can flag legitimate long procedures or follow-up visits; they are review prompts, not diagnoses or automatic decisions.

The appointment duration catalog in `data/appointment_catalog.json` is static educational reference data, labeled with a source and date. Missing, malformed, or invalid content falls back to the documented built-in sample.

## Operation history

Successful patient, doctor, and room registrations; edits; scheduling; deletion; and cancellation each append an immutable `OperationEntry` with timestamp, operation type, numeric value, value unit, resulting state, and subject ID. Resource operations use `records`; appointment scheduling and cancellation use `minutes`. Analytics derive totals grouped by operation type and month from the history, so unlike units are never combined. Failed domain operations do not append entries.

Resources can be deleted only when no appointment record references them. This keeps cancelled appointments' historical patient, doctor, and room associations intact. Updates that would invalidate a scheduled visit are rejected before changing stored state. Availability can contain multiple separate windows; JSON stores each window as an ISO date/time pair.

## UML

See [`class_diagram.puml`](class_diagram.puml). The diagram keeps the Stage 1 composition design while documenting the Stage 3 appointment subclasses.

## Scope

This educational example uses single-process local JSON persistence. It is not designed as a production clinical record system or for concurrent writes.
