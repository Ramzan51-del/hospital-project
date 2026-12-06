# Hospital Resource Management System

An educational Python application for managing patients, doctors, rooms, and appointments. It demonstrates OOP contracts, composition, polymorphic appointment behavior, immutable value objects, scheduling/search algorithms, operation history, JSON persistence, analytics, anomaly rules, and a minimal Flask interface.

## Requirements and run

Python 3.10 or newer is required.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m hospital_system.web.app
```

Open <http://127.0.0.1:5000>. Register patients, doctors, and rooms with one or more availability windows, schedule routine or emergency visits, update resources from the overview, and delete resources that are not referenced by appointment history. Filter the visit report by date, visit type, and duration, cancel appointments, and inspect analytics. Routine appointments need at least one hour of notice; emergency appointments can be booked immediately. Both require available doctor and room resources. Resource updates are rejected if they would invalidate a scheduled visit.

The application writes records and operation history to `data/hospital.json`. The appointment duration reference is `data/appointment_catalog.json`. Missing or malformed JSON is handled with an empty hospital or the built-in catalog fallback.

## Tests

```powershell
python -m unittest discover -s tests -v
```

The suite covers scheduling conflicts and back-to-back visits, safe resource updates/deletions, dependency injection with `unittest.mock`, immutable `Duration` math, the two appointment rules, multi-window availability, report filters, unit-aware iterative history totals, analytics, anomaly thresholds, catalog fallback, and JSON persistence recovery/round-trip. Flask is installed by the requirements file for web route tests.

## Project map

```text
hospital_system/
  domain/       models, contracts, exceptions, value objects, operation entries
  services/     scheduler, search, validation, analytics, log, anomalies, catalog
  storage/      JSON conversion and persistence
  web/          Flask routes and templates
  hospital.py   dependency-injected coordinator
data/           static sample appointment catalog
docs/           architecture notes and PlantUML class diagram
tests/          unit and web tests
```

## AI Usage Statement

OpenAI Codex (GPT-6) was used in the tests, and documentation sections of this project. The tool was utilized via the prompts for code generation, algorithm editing, and documentation.The output generated has been reviewed and verified by me for technical accuracy, safety, and originality. I bear full responsibility for the work.
