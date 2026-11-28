# System architecture

## Implemented prototype

```text
Browser dashboard
    | same-origin HTTP / JSON
Python standard-library HTTP server
    |-- coverage geometry and input validation
    |-- observation and safety-interlock validation
    `-- SQLite persistence
```

The server binds to `127.0.0.1:8000` by default. The dashboard is static HTML/CSS/JavaScript served by the same process. SQLite stores only local mission previews, manually entered observations, and simulation events.

### Coverage preview

The planner projects a small GPS polygon into a local equirectangular east/north frame, rejects malformed or self-intersecting polygons, then intersects evenly spaced horizontal scanlines with the polygon. Each interior interval becomes its own scan segment. Concave boundaries can therefore yield multiple segments on a lane. The planner does not connect segments, model terrain or obstacles, check geofences, estimate battery endurance, or produce an autopilot mission file. The result explicitly sets flight upload and spraying to disabled.

### Observation and treatment simulation

Observation records are supplied by an operator and tagged `manual_record`; there is no image detector. A treatment simulation is tied to an existing observation and requires explicit safe-state flags, no manual override, wind below the supplied limit, tank level of at least 15%, and battery of at least 20%. These thresholds are software demo interlocks, not chemical application recommendations or validated aircraft limits. Results explicitly record `spray_actuated: false`.

## Not yet designed or verified

No values for aircraft mass, payload, propulsion, battery, nozzle, flow rate, camera calibration, target ground resolution, operating conditions, or flight regulations were supplied. Consequently, no thrust, endurance, chemical dose, localization accuracy, or real flight-path calculation is claimed.

Recommended integration boundaries for a later, separately reviewed phase:

- Perception service: versioned model, reproducible dataset split, measured held-out metrics, and camera-frame provenance.
- Localization service: camera intrinsics/extrinsics, synchronized pose, uncertainty estimates, and field validation.
- Flight adapter: SITL first; separate process and resource budget from perception; explicit failsafe state machine.
- Spray controller: hardware-in-the-loop tests and independent physical interlocks; never trust a perception result alone to actuate.
- Operator application: authenticated, authorized, auditable mission approval before any hardware integration.

## Local API summary

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Report simulation-only capabilities |
| GET | `/api/state` | Read the latest preview and local counts |
| GET | `/api/detections` | List operator-entered observation records |
| POST | `/api/missions/preview` | Validate a polygon and save scan-segment preview |
| POST | `/api/detections` | Save a manual geotagged observation |
| POST | `/api/detections/{id}/simulate-treatment` | Record a non-actuating simulation if interlocks pass |
