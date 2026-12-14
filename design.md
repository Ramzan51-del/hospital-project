# Hospital Resource Management System — Design

## 1. Purpose and scope

This project is an educational hospital resource manager for patients, doctors, rooms, and appointments. It demonstrates object-oriented design, basic scheduling and search algorithms, JSON persistence, a small web interface, and unit testing. It is a local single-process example, not a production clinical records system.

The work follows the assignment stages:

- **Stage 1 — Architecture:** domain models, composition, and contracts.
- **Stage 2 — Basic implementation:** coordination, validation, operation history, scheduling, search, and summaries.
- **Stage 3 — Advanced application:** polymorphic appointment policies, persistence, anomaly rules, analytics, and the Flask interface.

## 2. Architectural organization

The package is organized by responsibility:

| Location | Responsibility |
|---|---|
| `hospital_system/domain/` | Domain records, protocols, exceptions, value objects, and operation entries. |
| `hospital_system/services/` | Scheduling, search, validation, analytics, operation summaries, anomaly detection, and reference data. |
| `hospital_system/hospital.py` | Central coordinator. Accepts services and persistence through constructor injection and owns the associations between records. |
| `hospital_system/storage/json_store.py` | JSON serialization, deserialization, and file access. |
| `hospital_system/web/` | Flask routes and Jinja templates for data entry, management, and reports. |
| `tests/` | Unit and route tests, including a mocked scheduler dependency. |
| `data/appointment_catalog.json` | Dated static sample data for default visit durations. |

The class diagram is in [`class_diagram.puml`](class_diagram.puml); implementation details are also described in [`architecture.md`](architecture.md).

```mermaid
classDiagram
    class Identifiable {
        <<protocol>>
        +id str
    }
    class Schedulable {
        <<protocol>>
        +is_available(start, end) bool
    }
    class Patient
    class Doctor
    class Room
    class Appointment {
        <<abstract>>
        +start datetime
        +end datetime
        +status str
        +duration Duration
        +validate_booking(now)
    }
    class RoutineAppointment
    class EmergencyAppointment
    class Duration {
        <<immutable value object>>
        +minutes int
        +__add__(other) Duration
        +__sub__(other) Duration
    }
    class Hospital
    class Scheduler
    class SearchService
    class AnalyticsService
    class OperationLog
    class JsonStore

    Appointment <|-- RoutineAppointment
    Appointment <|-- EmergencyAppointment
    Appointment *-- Patient
    Appointment *-- Doctor
    Appointment *-- Room
    Patient ..|> Identifiable
    Doctor ..|> Identifiable
    Doctor ..|> Schedulable
    Room ..|> Identifiable
    Room ..|> Schedulable
    Appointment ..|> Identifiable
    Hospital o-- Scheduler : injected
    Hospital o-- SearchService : injected
    Hospital o-- AnalyticsService : injected
    Hospital o-- OperationLog : injected
    Hospital o-- JsonStore : injected
```

## 3. Domain model and OOP decisions

`Patient`, `Doctor`, and `Room` are separate immutable records. IDs and other record fields cannot be reassigned after construction. Doctor and room availability is an immutable collection of start/end datetime windows.

An `Appointment` is composed of exactly one patient, doctor, and room, plus its start/end time and status. The appointment holds object references so application code can navigate directly to the assigned resources. JSON stores their IDs and reconnects the references during loading.

`Identifiable` and `Schedulable` are structural protocols. `Doctor` and `Room` satisfy `Schedulable` by providing `is_available(start, end)`; no shared inheritance base is required for those resources.

`Appointment` is an abstract base class for two policies:

- `RoutineAppointment` requires at least one hour of notice.
- `EmergencyAppointment` can be booked immediately, but cannot begin in the past.

The scheduler calls `validate_booking` on the appointment instance. The different rule is selected through polymorphism, without client code branching on a concrete appointment class. Both types still require doctor and room availability and must not conflict with existing scheduled visits.

`Duration` is a frozen whole-minute value object. It supports addition, subtraction, and equality with other durations. It rejects non-positive values and incompatible arithmetic types instead of silently mixing units.

## 4. Coordinator and state changes

`Hospital` is the application coordinator. It receives `Scheduler`, `SearchService`, `AnalyticsService`, `OperationLog`, `AnomalyDetector`, reference data, and `JsonStore` dependencies through its constructor (using defaults when not supplied). It maintains dictionaries keyed by stable IDs and exposes read-only mapping views.

State-changing behavior is performed through coordinator methods: registering/updating/deleting resources, scheduling, and cancelling appointments. Failed validation or conflict checks happen before the collection changes and do not create operation entries. Resource updates are rejected if they would invalidate a scheduled appointment. A patient/doctor/room cannot be deleted while any appointment record, including a cancelled one, still references it; this preserves historical links.

Every successful state change appends an immutable `OperationEntry` with timestamp, operation type, numeric value, explicit value unit, resulting state, and subject ID. Resource changes use `records`; scheduling and cancellation use `minutes`. Summaries group by operation type and month so record counts are not added to duration values.

## 5. Algorithms and calculations

### Scheduling

The scheduler scans each doctor availability window from the later of its start or the requested earliest time. It advances by a configurable increment, five minutes by default, and checks that:

1. The complete requested duration fits in the doctor window.
2. At least one room is available for the full interval.
3. The patient and doctor have no overlapping scheduled appointment.
4. The room has no overlapping scheduled appointment.

It chooses the earliest feasible candidate across the windows it scans. If no candidate is found, it raises an appointment error. With `S` candidate start times, `R` rooms, and `A` existing appointments, the straightforward scan is approximately `O(S × R × A)`. A larger scan step can miss a valid start between increments; this is an explicit simplicity/precision trade-off.

For a user-selected exact interval with automatic room selection, the coordinator chooses a room available for that interval; it does not silently move the appointment to another time.

### Search and report filters

`SearchService` performs a linear pass over appointments and can filter by date/time bounds, case-insensitive category, and minimum/maximum duration. Invalid ranges raise `ValidationError`; a valid query with no matches returns an empty list. Complexity is `O(A)` for `A` appointment records.

The web report accepts date range, category, and duration filters and passes them to the search service. The reporting route displays the matching appointments and their active count.

### Analytics

- **Doctor workload:** count of active scheduled appointments per doctor.
- **Average visit duration:** arithmetic mean of active appointment minutes, rounded to two decimal places; zero if there are no active visits.
- **Occupancy:** total minutes of active visits divided by the sum of configured room availability minutes, rounded to four decimal places; zero if no room capacity is declared. Availability windows are expected not to overlap for this simplified calculation.
- **Busiest day/category/top doctors:** counts are derived from active appointments, with deterministic ordering for ties where applicable.
- **Operation summaries:** totals are recalculated by iterating over operation history, grouped by operation type and calendar month, retaining the stored unit.

### Anomaly rules

`AnomalyDetector` uses configurable thresholds. The defaults flag visits longer than 180 minutes and patients with more than four scheduled visits in the preceding 24 hours. These are review prompts only: legitimate procedures and follow-ups can trigger false positives.

## 6. Persistence and reference data

`JsonStore.to_dict` converts domain data to JSON-compatible dictionaries. Datetimes are stored as ISO strings, availability is stored as multiple ISO start/end pairs, and appointment associations are stored as resource IDs. Appointment category and operation value units are persisted as well.

`JsonStore.from_dict` rebuilds the model objects and resolves appointment IDs back to patient, doctor, and room references. `load` treats a missing or corrupt JSON document as an empty dataset; malformed individual records and dangling references are skipped. Writes use a temporary file followed by an atomic replacement.

`ReferenceDataService` reads the static dated catalog in `data/appointment_catalog.json`. Missing, corrupt, or invalid catalog data falls back to built-in sample durations. No live scraping or external service is required.

## 7. Web interface

The Flask application provides these user-facing pages/actions:

| Route | Purpose |
|---|---|
| `GET /` | Overview of patients, doctors, rooms, and active appointment count; resource edit/remove links. |
| `GET/POST /register` | Register or update a patient, doctor, or room, including multiple availability windows. The same route handles guarded resource deletion. |
| `GET/POST /schedule` | Record a routine or emergency appointment; choose a room or request automatic room selection. |
| `GET/POST /report` | Filter appointments and cancel a scheduled appointment. |
| `GET /analytics` | Show workload, occupancy, busiest day, category counts, operation summaries, and anomaly flags. |

The interface is intentionally small and uses local templates and CSS. It has no authentication and should only use synthetic data for coursework demonstrations.

## 8. Validation, exceptions, and tests

Domain constructors validate required IDs/names and immutable availability windows. Interval validation rejects invalid datetimes, non-positive intervals, mixed naive/aware datetimes, and fractional-minute durations. Custom domain exceptions distinguish validation problems, unavailable resources, conflicts, and missing records; the Flask layer converts expected errors into user-visible messages.

The test suite uses `unittest`. It covers normal scheduling and cancellation, conflicts, back-to-back visits, multiple availability windows, update/delete safety, filtering, value-object arithmetic/immutability, polymorphic booking rules, iterative unit-aware summaries, JSON round-trips and corruption recovery, catalog fallback, anomaly thresholds, and Flask route workflows. `unittest.mock` verifies that the coordinator uses injected scheduler dependencies.

Run the complete suite from the project root:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## 9. Limitations and future work

The scheduler uses a discrete time step and may miss a feasible start that falls between increments. JSON persistence is intended for a single local process and does not coordinate concurrent writes. Availability and occupancy calculations assume sensible, non-overlapping windows. The application has no authentication, database, or production-grade privacy controls; do not enter real patient data into this coursework project.

Possible next steps include a more precise event-based scheduler, availability-window overlap validation, configurable anomaly rules in the UI, and exportable reports. The required AI Usage Statement is maintained at the end of the project README.
