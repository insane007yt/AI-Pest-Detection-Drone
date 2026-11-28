"""Dependency-free local HTTP API and dashboard server."""

from __future__ import annotations

import json
import math
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from drone_app.domain import ValidationError, plan_coverage, validate_treatment_simulation
from drone_app.storage import Store


ROOT = Path(__file__).resolve().parent.parent
DASHBOARD = ROOT / "dashboard" / "index.html"
DB_PATH = Path(os.environ.get("PEST_DRONE_DB", str(ROOT / "data" / "field_ops.sqlite3")))
MAX_BODY_BYTES = 1_000_000
store = Store(DB_PATH)


def _validate_detection(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValidationError("request body must be an object")
    try:
        if any(
            isinstance(payload[key], bool)
            for key in ("latitude", "longitude", "confidence")
        ):
            raise TypeError("boolean is not a number")
        latitude = float(payload["latitude"])
        longitude = float(payload["longitude"])
        confidence = float(payload["confidence"])
    except (KeyError, TypeError, ValueError) as error:
        raise ValidationError("latitude, longitude, and confidence must be numbers") from error
    if not all(math.isfinite(value) for value in (latitude, longitude, confidence)):
        raise ValidationError("latitude, longitude, and confidence must be finite")
    if not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
        raise ValidationError("coordinates are outside valid GPS ranges")
    if not 0 <= confidence <= 1:
        raise ValidationError("confidence must be between 0 and 1")
    category = payload.get("pest_category")
    if not isinstance(category, str) or not category.strip() or len(category) > 100:
        raise ValidationError("pest_category must be a non-empty string of at most 100 characters")
    severity = payload.get("severity")
    if severity not in ("low", "medium", "high"):
        raise ValidationError("severity must be low, medium, or high")
    return {
        "latitude": latitude,
        "longitude": longitude,
        "pest_category": category.strip(),
        "confidence": confidence,
        "severity": severity,
    }


class RequestHandler(BaseHTTPRequestHandler):
    server_version = "PestDroneSim/0.1"

    def _send_json(self, status: int, value: Any) -> None:
        body = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> Any:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError as error:
            raise ValidationError("invalid Content-Length header") from error
        if length <= 0 or length > MAX_BODY_BYTES:
            raise ValidationError("request body must be between 1 byte and 1 MB")
        try:
            return json.loads(self.rfile.read(length))
        except (json.JSONDecodeError, UnicodeDecodeError) as error:
            raise ValidationError("request body must contain valid JSON") from error

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/":
            try:
                body = DASHBOARD.read_bytes()
            except OSError:
                self._send_json(500, {"error": "dashboard file could not be read"})
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)
        elif path == "/api/health":
            self._send_json(
                200,
                {
                    "status": "ok",
                    "mode": "simulation",
                    "ai_model_loaded": False,
                    "flight_controller_connected": False,
                    "hardware_actuation_enabled": False,
                },
            )
        elif path == "/api/state":
            self._send_json(
                200,
                {
                    "mode": "simulation",
                    "ai_model": "not configured",
                    "flight_controller": "not connected",
                    "spray_actuator": "disabled",
                    "mission": store.latest_mission(),
                    "counts": store.counts(),
                },
            )
        elif path == "/api/detections":
            self._send_json(200, {"items": store.list_detections()})
        else:
            self._send_json(404, {"error": "not found"})

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        try:
            payload = self._read_json()
            if path == "/api/missions/preview":
                if not isinstance(payload, dict):
                    raise ValidationError("request body must be an object")
                boundary = payload.get("boundary")
                plan = plan_coverage(
                    boundary,
                    payload.get("lane_spacing_m", 5),
                    payload.get("altitude_m", 10),
                    payload.get("speed_mps", 2),
                )
                self._send_json(200, store.save_mission(boundary, plan))
            elif path == "/api/detections":
                self._send_json(201, store.add_detection(_validate_detection(payload)))
            elif path.startswith("/api/detections/") and path.endswith("/simulate-treatment"):
                detection_id = path.removeprefix("/api/detections/").removesuffix(
                    "/simulate-treatment"
                )
                if not detection_id or "/" in detection_id:
                    self._send_json(404, {"error": "detection not found"})
                    return
                if store.get_detection(detection_id) is None:
                    self._send_json(404, {"error": "detection not found"})
                    return
                result = validate_treatment_simulation(payload)
                self._send_json(
                    201, store.add_treatment_simulation(detection_id, result)
                )
            else:
                self._send_json(404, {"error": "not found"})
        except ValidationError as error:
            self._send_json(400, {"error": str(error)})

    def log_message(self, format: str, *args: Any) -> None:
        print(f"{self.address_string()} - {format % args}")


def main() -> None:
    host = os.environ.get("PEST_DRONE_HOST", "127.0.0.1")
    port = int(os.environ.get("PEST_DRONE_PORT", "8000"))
    server = ThreadingHTTPServer((host, port), RequestHandler)
    print(f"Simulation dashboard available at http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
