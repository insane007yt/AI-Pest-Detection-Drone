# AI Pest Detection Drone

> **Project status: simulation-first software prototype.** This repository currently contains a local ground-station dashboard, small-field coverage preview, SQLite-backed manual observations, and non-actuating treatment-safety demonstrations. It is **not** a complete, autonomous, or flight-ready drone system.

The long-term project goal is to survey crop fields, help operators map pest observations, and support safe, targeted treatment. This first implementation deliberately does not connect to a camera, AI model, aircraft, autopilot, or spraying hardware.

## Contents

- [Project status and capabilities](#project-status-and-capabilities)
- [Quick start](#quick-start)
- [Using the dashboard](#using-the-dashboard)
- [Local API](#local-api)
- [Validation and tests](#validation-and-tests)
- [Project structure](#project-structure)
- [Safety, privacy, and limitations](#safety-privacy-and-limitations)
- [Development roadmap](#development-roadmap)
- [Documentation](#documentation)
- [Troubleshooting](#troubleshooting)

## Project status and capabilities

| Area | Available in this prototype |
|---|---|
| Local operations dashboard | Yes; served by the Python application |
| Field survey preview | GPS polygon validation and scan-segment preview |
| Concave field outlines | Supported when the boundary is a valid, simple polygon |
| Observation records | Manual geotagged entries stored locally |
| Treatment safeguards | Validates demo conditions and records simulation events only |
| Persistent storage | SQLite database on the local machine |
| AI pest detection | **Not implemented**; no model or inference runs |
| Flight or spraying hardware | **Not connected**; no commands or actuation are available |

Project targets mentioned in the original concept—such as dataset size, detection accuracy, inference latency, pesticide reduction, and yield improvement—are **targets, not measured results**. This prototype does not substantiate those claims.

## Quick start

### Requirements

- Python 3.10 or later.
- No third-party Python packages are needed for the current prototype.
- A modern browser for the dashboard.

### Run on Windows PowerShell

From the project directory:

```powershell
python --version
python -m unittest discover -s tests -v
python run.py
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000) in your browser. The server binds to loopback by default.

To select another local port:

```powershell
$env:PEST_DRONE_PORT = "8010"
python run.py
```

To use another local SQLite file:

```powershell
$env:PEST_DRONE_DB = "data\local-field-ops.sqlite3"
python run.py
```

The default database is created automatically at `data/field_ops.sqlite3` when the application starts. Database files and Python bytecode are excluded from Git.

### Run on macOS or Linux

```sh
python3 --version
python3 -m unittest discover -s tests -v
python3 run.py
```

For a different port or database path, set `PEST_DRONE_PORT` or `PEST_DRONE_DB` in the shell before starting the application.

## Using the dashboard

1. Start the server and open the local dashboard.
2. Enter the southwest latitude and longitude for your sketch origin, plus the sketch width in meters.
3. Click at least three points on the map in boundary order. The map is a local sketch, not a basemap.
4. Choose lane spacing, preview altitude, and preview speed, then select **Generate preview**.
5. Review the saved scan segments and estimated area. The result is a planning visualization only; it is not an autopilot mission.
6. To try the record-keeping UI, manually enter a category, severity, confidence, and GPS position. The record is clearly labeled as operator-entered; no image inference occurs.
7. Optionally select an observation and submit a treatment-simulation request. Every required interlock must pass. A successful request writes a simulation record and never operates hardware.

The map uses a local equirectangular approximation for small areas. The chosen sketch width represents the map's east-west and north-south span; drawing near the edge can produce a degenerate polygon that validation rejects. For meaningful area estimates, use a small field, an accurate origin, and a sketch that stays well within the map boundary.

## Local API

All endpoints are local to the application. Request bodies use JSON. The service does not provide authentication and is intended for loopback-only development.

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/health` | Report application mode and whether model, flight, or actuation integrations are available |
| `GET` | `/api/state` | Read the latest saved field preview and local record counts |
| `GET` | `/api/detections` | List recent manual observation records |
| `POST` | `/api/missions/preview` | Validate a GPS boundary, generate scan segments, and save a preview |
| `POST` | `/api/detections` | Save an operator-entered observation |
| `POST` | `/api/detections/{id}/simulate-treatment` | Record a non-actuating simulation if all interlocks pass |

Validation errors return HTTP `400`; unknown routes or observation IDs return HTTP `404`. The observation list is limited to the latest 500 records.

### Generate a field preview

```json
{
  "boundary": [
    { "lat": 12.0, "lon": 77.0 },
    { "lat": 12.0, "lon": 77.001 },
    { "lat": 12.001, "lon": 77.001 },
    { "lat": 12.001, "lon": 77.0 }
  ],
  "lane_spacing_m": 5,
  "altitude_m": 10,
  "speed_mps": 2
}
```

`boundary` is required. `lane_spacing_m`, `altitude_m`, and `speed_mps` are optional; their defaults are `5`, `10`, and `2`. Supported ranges are respectively 0.5–100 m, 1–120 m, and 0.1–20 m/s. Coordinates must be finite GPS latitude/longitude values. Polygons must contain at least three points and may not self-intersect.

Example request:

```powershell
$body = @{
    boundary = @(
        @{ lat = 12.0; lon = 77.0 }
        @{ lat = 12.0; lon = 77.001 }
        @{ lat = 12.001; lon = 77.001 }
        @{ lat = 12.001; lon = 77.0 }
    )
    lane_spacing_m = 5
} | ConvertTo-Json -Depth 5

Invoke-RestMethod `
    -Uri "http://127.0.0.1:8000/api/missions/preview" `
    -Method Post `
    -ContentType "application/json" `
    -Body $body
```

The response includes the preview segments, estimated area, selected parameters, and explicit `flight_upload_enabled: false` status. It does not generate transit paths between scan segments or check terrain, obstacles, geofences, regulations, battery capacity, or aircraft performance.

### Record an observation

```json
{
  "latitude": 12.0005,
  "longitude": 77.0005,
  "pest_category": "manual field check",
  "confidence": 1.0,
  "severity": "medium"
}
```

`severity` must be `low`, `medium`, or `high`; confidence must be between 0 and 1. These values are operator inputs, not classifier output.

### Record a treatment simulation

Send a `POST` to `/api/detections/{id}/simulate-treatment`, where `{id}` is an existing observation ID:

```json
{
  "simulation_only": true,
  "operator_approved": true,
  "localization_ok": true,
  "comms_ok": true,
  "mission_valid": true,
  "wind_ok": true,
  "manual_override": false,
  "wind_mps": 1.0,
  "wind_limit_mps": 3.0,
  "tank_level_pct": 80,
  "battery_pct": 90
}
```

Every listed safe-state flag must have the shown safe value; wind must not exceed its positive limit, tank level must be at least 15%, and battery must be at least 20%. These are example software interlocks, not validated operational thresholds or pesticide-use advice. An accepted response explicitly reports `mode: "simulation"` and `spray_actuated: false`.

## Validation and tests

Run the unit tests from the project root:

```powershell
python -m unittest discover -s tests -v
```

Coverage-planner tests exercise rectangular and concave boundaries, invalid spacing, and self-intersection rejection. Interlock tests check successful simulation recording and rejection of missing simulation consent, manual override, and unsafe wind.

The API and browser dashboard should also be checked when changing server or UI behavior:

1. Start `python run.py`.
2. Open the dashboard and generate a preview for a small test polygon.
3. Confirm preview segments render and the reported status remains simulation-only.
4. Save a manual observation and confirm it persists after refreshing the page.
5. Confirm an unsafe treatment request is rejected and an accepted simulation says no hardware was actuated.
6. Check `GET /api/health` for `ai_model_loaded: false`, `flight_controller_connected: false`, and `hardware_actuation_enabled: false`.

No hardware, model performance, flight safety, or agricultural outcome is tested by these checks.

## Project structure

```text
.
├── dashboard/
│   └── index.html              # Self-contained local browser dashboard
├── documentation/
│   ├── architecture.md         # Implemented architecture and future boundaries
│   └── safety.md               # Safety limits and pre-field validation plan
├── drone_app/
│   ├── domain.py               # Polygon planning and treatment interlocks
│   ├── server.py               # Standard-library HTTP API and static UI server
│   └── storage.py              # SQLite persistence
├── tests/
│   └── test_domain.py          # Focused standard-library unit tests
├── .gitignore
├── requirements.txt            # Notes that the prototype has no external dependencies
└── run.py                      # Application entry point
```

## Safety, privacy, and limitations

- The application has **no** MAVLink, autopilot, GPIO, UART, camera, pump, or valve integration.
- Preview lines are not validated routes; they cannot be uploaded to a flight controller.
- There is no trained model, image-processing pipeline, labelled dataset, camera calibration, target localization, or measured detection performance.
- Observation entries are manual. Treatment records are simulations; no actuation code is present.
- The default server listens on `127.0.0.1`. The unauthenticated API must not be exposed to a public or shared network.
- Records are stored locally in SQLite. Protect the project directory and its database according to your local data-handling requirements.
- Do not use this prototype to operate an aircraft, select a pesticide dose, or make real-world chemical application decisions.
- Before any physical testing, obtain qualified aviation and agricultural safety review, confirm applicable rules and product labels, and progress through simulation, SITL, hardware-in-the-loop, and supervised water-only testing.

See [safety boundaries and validation plan](documentation/safety.md) for additional safeguards and required pre-field checks.

## Development roadmap

The following work is **not yet implemented** and requires project-specific decisions and validation:

1. Select crop and pest classes; source an appropriately licensed dataset with field/session-level splits and annotation provenance.
2. Build preprocessing, training, export, and held-out evaluation pipelines; report measured results instead of assuming project targets.
3. Select and test the camera, calibration procedure, companion computer, autopilot, aircraft, and communication interfaces.
4. Establish coordinate/time synchronization and quantify target-location uncertainty.
5. Develop flight-control integration in software-in-the-loop before hardware-in-the-loop.
6. Design any spray subsystem only after specialist review of aircraft payload, application requirements, drift constraints, and failsafe behavior.
7. Add authenticated operator workflows, auditable approvals, deployment hardening, and end-to-end testing before any field trial.

Aircraft mass, thrust, endurance, chemical flow rate, localization accuracy, and real-world performance are intentionally unspecified until actual components, operating conditions, and applicable requirements are known.

## Documentation

- [System architecture](documentation/architecture.md)
- [Safety boundaries and validation plan](documentation/safety.md)

## Troubleshooting

| Symptom | Check |
|---|---|
| `python` is not recognized | Install Python 3.10+ and ensure it is available in `PATH`; on some systems use `python3`. |
| Port `8000` is already in use | Set `PEST_DRONE_PORT` to another available local port and restart the server. |
| Dashboard cannot reach the API | Keep the server running and open the page from the same server origin rather than opening the HTML file directly. |
| A field preview is rejected | Check GPS ranges, field size, adjacent duplicate points, polygon self-intersections, and preview parameter ranges. |
| No scan lines appear | Enter the GPS origin and sketch width, draw at least three distinct points, then generate the preview. |
| Treatment simulation is rejected | Review every required safety checkbox, manual-override state, wind and wind limit, tank percentage, and battery percentage. |
| Data does not appear on another machine | The SQLite database is local to the configured path; this prototype does not synchronize or upload data. |
