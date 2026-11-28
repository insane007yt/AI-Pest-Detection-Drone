"""Safe, simulation-only field planning and treatment interlocks."""

from __future__ import annotations

import math
from typing import Any


class ValidationError(ValueError):
    """Raised when an input is invalid for the simulation."""


def _number(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValidationError(f"{name} must be a number")
    result = float(value)
    if not math.isfinite(result):
        raise ValidationError(f"{name} must be finite")
    return result


def _cross(a: tuple[float, float], b: tuple[float, float], c: tuple[float, float]) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - b[0])


def _on_segment(
    a: tuple[float, float], b: tuple[float, float], point: tuple[float, float]
) -> bool:
    epsilon = 1e-8
    return (
        min(a[0], b[0]) - epsilon <= point[0] <= max(a[0], b[0]) + epsilon
        and min(a[1], b[1]) - epsilon <= point[1] <= max(a[1], b[1]) + epsilon
    )


def _segments_intersect(
    a: tuple[float, float],
    b: tuple[float, float],
    c: tuple[float, float],
    d: tuple[float, float],
) -> bool:
    epsilon = 1e-8
    ab_c = _cross(a, b, c)
    ab_d = _cross(a, b, d)
    cd_a = _cross(c, d, a)
    cd_b = _cross(c, d, b)

    if (
        ((ab_c > epsilon and ab_d < -epsilon) or (ab_c < -epsilon and ab_d > epsilon))
        and ((cd_a > epsilon and cd_b < -epsilon) or (cd_a < -epsilon and cd_b > epsilon))
    ):
        return True
    return (
        (abs(ab_c) <= epsilon and _on_segment(a, b, c))
        or (abs(ab_d) <= epsilon and _on_segment(a, b, d))
        or (abs(cd_a) <= epsilon and _on_segment(c, d, a))
        or (abs(cd_b) <= epsilon and _on_segment(c, d, b))
    )


def _project_boundary(
    boundary: Any,
) -> tuple[list[tuple[float, float]], float, float]:
    if not isinstance(boundary, list) or len(boundary) < 3:
        raise ValidationError("boundary must contain at least three latitude/longitude points")

    geographic: list[tuple[float, float]] = []
    for index, point in enumerate(boundary):
        if not isinstance(point, dict) or "lat" not in point or "lon" not in point:
            raise ValidationError(f"boundary point {index} must contain lat and lon")
        lat = _number(point["lat"], f"boundary[{index}].lat")
        lon = _number(point["lon"], f"boundary[{index}].lon")
        if not -90 <= lat <= 90 or not -180 <= lon <= 180:
            raise ValidationError(f"boundary point {index} is outside valid GPS coordinates")
        geographic.append((lat, lon))

    mean_lat = sum(point[0] for point in geographic) / len(geographic)
    mean_lon = sum(point[1] for point in geographic) / len(geographic)
    longitude_scale = 111_320.0 * math.cos(math.radians(mean_lat))
    if abs(longitude_scale) < 1:
        raise ValidationError("field is too close to a pole for this local projection")

    projected = [
        (
            (lon - mean_lon) * longitude_scale,
            (lat - mean_lat) * 111_320.0,
        )
        for lat, lon in geographic
    ]

    if any(
        math.dist(projected[i], projected[(i + 1) % len(projected)]) < 0.01
        for i in range(len(projected))
    ):
        raise ValidationError("boundary contains duplicate or near-duplicate adjacent points")

    count = len(projected)
    for i in range(count):
        a, b = projected[i], projected[(i + 1) % count]
        for j in range(i + 1, count):
            if j == i or j == (i + 1) % count or (j + 1) % count == i:
                continue
            c, d = projected[j], projected[(j + 1) % count]
            if _segments_intersect(a, b, c, d):
                raise ValidationError("boundary must be a simple polygon without self-intersections")

    twice_area = sum(
        projected[i][0] * projected[(i + 1) % count][1]
        - projected[(i + 1) % count][0] * projected[i][1]
        for i in range(count)
    )
    if abs(twice_area) < 0.02:
        raise ValidationError("boundary area is too small")
    return projected, mean_lat, mean_lon


def _to_geographic(
    point: tuple[float, float], mean_lat: float, mean_lon: float
) -> dict[str, float]:
    lat = mean_lat + point[1] / 111_320.0
    lon_scale = 111_320.0 * math.cos(math.radians(mean_lat))
    lon = mean_lon + point[0] / lon_scale
    return {"lat": round(lat, 8), "lon": round(lon, 8)}


def plan_coverage(
    boundary: Any,
    lane_spacing_m: Any = 5.0,
    altitude_m: Any = 10.0,
    speed_mps: Any = 2.0,
) -> dict[str, Any]:
    """Create independent in-polygon scan segments; this is not a flight mission."""
    spacing = _number(lane_spacing_m, "lane_spacing_m")
    altitude = _number(altitude_m, "altitude_m")
    speed = _number(speed_mps, "speed_mps")
    if not 0.5 <= spacing <= 100:
        raise ValidationError("lane_spacing_m must be between 0.5 and 100 meters")
    if not 1 <= altitude <= 120:
        raise ValidationError("altitude_m must be between 1 and 120 meters")
    if not 0.1 <= speed <= 20:
        raise ValidationError("speed_mps must be between 0.1 and 20 meters per second")

    polygon, mean_lat, mean_lon = _project_boundary(boundary)
    min_x = min(point[0] for point in polygon)
    max_x = max(point[0] for point in polygon)
    min_y = min(point[1] for point in polygon)
    max_y = max(point[1] for point in polygon)
    lane_count = max(1, math.ceil((max_y - min_y) / spacing))
    scan_ys = [
        min_y + (max_y - min_y) * (index + 0.5) / lane_count
        for index in range(lane_count)
    ]

    segments: list[dict[str, Any]] = []
    for lane_index, scan_y in enumerate(scan_ys):
        intersections: list[float] = []
        for index, point in enumerate(polygon):
            next_point = polygon[(index + 1) % len(polygon)]
            x1, y1 = point
            x2, y2 = next_point
            if (y1 <= scan_y < y2) or (y2 <= scan_y < y1):
                intersections.append(x1 + (scan_y - y1) * (x2 - x1) / (y2 - y1))
        intersections.sort()
        if len(intersections) % 2:
            raise ValidationError("could not safely resolve field polygon scanline")

        spans = [
            (intersections[index], intersections[index + 1])
            for index in range(0, len(intersections), 2)
            if intersections[index + 1] - intersections[index] > 0.01
        ]
        if lane_index % 2:
            spans = [(end, start) for start, end in reversed(spans)]

        for start_x, end_x in spans:
            start = _to_geographic((start_x, scan_y), mean_lat, mean_lon)
            end = _to_geographic((end_x, scan_y), mean_lat, mean_lon)
            segments.append(
                {
                    "lane": lane_index,
                    "start": start,
                    "end": end,
                    "spray_enabled": False,
                }
            )

    if not segments:
        raise ValidationError("field is too small to produce a scan segment")

    twice_area = sum(
        polygon[i][0] * polygon[(i + 1) % len(polygon)][1]
        - polygon[(i + 1) % len(polygon)][0] * polygon[i][1]
        for i in range(len(polygon))
    )
    return {
        "segments": segments,
        "segment_count": len(segments),
        "estimated_field_area_m2": round(abs(twice_area) / 2, 2),
        "lane_spacing_m": spacing,
        "altitude_m": altitude,
        "speed_mps": speed,
        "coordinate_model": "local equirectangular approximation",
        "flight_upload_enabled": False,
        "notes": [
            "Planning preview only; not validated for flight or obstacle clearance.",
            "Segments are independent; no transit paths are generated.",
            "Spraying is disabled for every scan segment.",
        ],
    }


_REQUIRED_SAFE_FLAGS = (
    "operator_approved",
    "localization_ok",
    "comms_ok",
    "mission_valid",
    "wind_ok",
)


def validate_treatment_simulation(payload: Any) -> dict[str, Any]:
    """Require explicit safe-state flags and return an auditable simulation record."""
    if not isinstance(payload, dict):
        raise ValidationError("request body must be an object")
    if payload.get("simulation_only") is not True:
        raise ValidationError("simulation_only must be explicitly true; hardware actuation is unsupported")
    for flag in _REQUIRED_SAFE_FLAGS:
        if payload.get(flag) is not True:
            raise ValidationError(f"treatment simulation blocked: {flag} must be true")
    if payload.get("manual_override") is not False:
        raise ValidationError("treatment simulation blocked: manual_override must be false")

    wind = _number(payload.get("wind_mps"), "wind_mps")
    wind_limit = _number(payload.get("wind_limit_mps"), "wind_limit_mps")
    tank = _number(payload.get("tank_level_pct"), "tank_level_pct")
    battery = _number(payload.get("battery_pct"), "battery_pct")
    if wind < 0 or wind_limit <= 0 or wind > wind_limit:
        raise ValidationError("treatment simulation blocked: wind is outside the configured limit")
    if not 0 <= tank <= 100 or tank < 15:
        raise ValidationError("treatment simulation blocked: tank level must be at least 15%")
    if not 0 <= battery <= 100 or battery < 20:
        raise ValidationError("treatment simulation blocked: battery level must be at least 20%")
    return {
        "mode": "simulation",
        "spray_actuated": False,
        "status": "simulated",
        "recorded_conditions": {
            "wind_mps": wind,
            "wind_limit_mps": wind_limit,
            "tank_level_pct": tank,
            "battery_pct": battery,
        },
        "warning": "No pump, valve, drone, or other hardware was controlled.",
    }
