# Safety boundaries and validation plan

## Current safeguards

- The prototype has no MAVLink, autopilot, GPIO, UART, camera, pump, or valve integration.
- Every generated scan segment has spraying disabled; coverage previews cannot be uploaded to a flight controller.
- Treatment endpoint is explicitly named `simulate-treatment`, requires `simulation_only: true`, and records `spray_actuated: false`.
- Treatment simulation is blocked unless operator approval, localization, communications, mission validity, and wind checks are true; manual override must be false; tank and battery conditions are checked.
- The web server binds to loopback by default. The API has no authentication and must not be exposed on an untrusted network.

These are prototype guardrails, not a safety certification or operational approval.

## Before any physical testing

1. Establish applicable aviation and pesticide rules with qualified local operators and authorities.
2. Complete aircraft mass, thrust, power, payload, and failure-mode calculations against the exact selected components.
3. Define crop, pests, label-approved chemical, nozzle, droplet characteristics, wind envelope, exclusion zones, and application-rate limits with qualified agricultural specialists.
4. Calibrate camera and time synchronization; quantify geolocation uncertainty across altitude, attitude, latency, and GNSS quality.
5. Validate perception on a leakage-free, representative, independently held-out field dataset. Publish measured metrics and limitations.
6. Exercise mission logic in software simulation and autopilot SITL, including GPS loss, low battery, communication loss, geofence breach, invalid boundaries, and manual override.
7. Test interlocks with hardware-in-the-loop and water-only bench tests. A flight-critical controller must fail closed on stale, invalid, or missing messages.
8. Perform supervised, contained field trials only after independent safety review and required approvals.

Do not treat UI checkbox values, target metrics in the project brief, or this coverage preview as evidence that real-world conditions are safe.
