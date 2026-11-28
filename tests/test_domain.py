import unittest

from drone_app.domain import ValidationError, plan_coverage, validate_treatment_simulation


SQUARE = [
    {"lat": 12.0, "lon": 77.0},
    {"lat": 12.0, "lon": 77.001},
    {"lat": 12.001, "lon": 77.001},
    {"lat": 12.001, "lon": 77.0},
]


class CoveragePlannerTests(unittest.TestCase):
    def test_square_produces_in_boundary_scan_segments(self):
        result = plan_coverage(SQUARE, lane_spacing_m=10)
        self.assertGreater(result["segment_count"], 0)
        self.assertGreater(result["estimated_field_area_m2"], 1_000)
        self.assertFalse(result["flight_upload_enabled"])
        self.assertTrue(all(not segment["spray_enabled"] for segment in result["segments"]))

        latitudes = [point["lat"] for segment in result["segments"] for point in (segment["start"], segment["end"])]
        longitudes = [point["lon"] for segment in result["segments"] for point in (segment["start"], segment["end"])]
        self.assertTrue(all(12.0 < latitude < 12.001 for latitude in latitudes))
        self.assertTrue(all(77.0 <= longitude <= 77.001 for longitude in longitudes))

    def test_concave_polygon_yields_separate_scan_segments(self):
        concave = [
            {"lat": 12.0, "lon": 77.0},
            {"lat": 12.0, "lon": 77.003},
            {"lat": 12.001, "lon": 77.003},
            {"lat": 12.001, "lon": 77.002},
            {"lat": 12.0005, "lon": 77.002},
            {"lat": 12.0005, "lon": 77.001},
            {"lat": 12.001, "lon": 77.001},
            {"lat": 12.001, "lon": 77.0},
        ]
        result = plan_coverage(concave, lane_spacing_m=15)
        self.assertGreater(result["segment_count"], 2)

    def test_self_intersecting_boundary_is_rejected(self):
        bow_tie = [
            {"lat": 12.0, "lon": 77.0},
            {"lat": 12.001, "lon": 77.001},
            {"lat": 12.0, "lon": 77.001},
            {"lat": 12.001, "lon": 77.0},
        ]
        with self.assertRaisesRegex(ValidationError, "self-intersections"):
            plan_coverage(bow_tie)

    def test_invalid_spacing_is_rejected(self):
        with self.assertRaisesRegex(ValidationError, "lane_spacing_m"):
            plan_coverage(SQUARE, lane_spacing_m=0)


class TreatmentInterlockTests(unittest.TestCase):
    def setUp(self):
        self.safe_simulation = {
            "simulation_only": True,
            "operator_approved": True,
            "localization_ok": True,
            "comms_ok": True,
            "mission_valid": True,
            "wind_ok": True,
            "manual_override": False,
            "wind_mps": 1.0,
            "wind_limit_mps": 3.0,
            "tank_level_pct": 80,
            "battery_pct": 90,
        }

    def test_safe_request_is_recorded_as_non_actuating_simulation(self):
        result = validate_treatment_simulation(self.safe_simulation)
        self.assertEqual(result["mode"], "simulation")
        self.assertFalse(result["spray_actuated"])

    def test_treatment_is_blocked_without_explicit_simulation_confirmation(self):
        unsafe = {**self.safe_simulation, "simulation_only": False}
        with self.assertRaisesRegex(ValidationError, "simulation_only"):
            validate_treatment_simulation(unsafe)

    def test_treatment_is_blocked_during_manual_override(self):
        unsafe = {**self.safe_simulation, "manual_override": True}
        with self.assertRaisesRegex(ValidationError, "manual_override"):
            validate_treatment_simulation(unsafe)

    def test_treatment_is_blocked_when_wind_exceeds_limit(self):
        unsafe = {**self.safe_simulation, "wind_mps": 4.0}
        with self.assertRaisesRegex(ValidationError, "wind"):
            validate_treatment_simulation(unsafe)


if __name__ == "__main__":
    unittest.main()
