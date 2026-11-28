"""Small SQLite persistence layer for the local ground-station simulation."""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Store:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def initialize(self) -> None:
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS missions (
                    id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    boundary_json TEXT NOT NULL,
                    plan_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS detections (
                    id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    latitude REAL NOT NULL,
                    longitude REAL NOT NULL,
                    pest_category TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    severity TEXT NOT NULL,
                    source TEXT NOT NULL CHECK (source = 'manual_record')
                );
                CREATE TABLE IF NOT EXISTS treatment_simulations (
                    id TEXT PRIMARY KEY,
                    detection_id TEXT NOT NULL REFERENCES detections(id),
                    created_at TEXT NOT NULL,
                    result_json TEXT NOT NULL
                );
                """
            )

    def save_mission(self, boundary: list[dict[str, float]], plan: dict[str, Any]) -> dict[str, Any]:
        record = {
            "id": str(uuid.uuid4()),
            "created_at": utc_now(),
            "boundary": boundary,
            "plan": plan,
        }
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO missions (id, created_at, boundary_json, plan_json) VALUES (?, ?, ?, ?)",
                (
                    record["id"],
                    record["created_at"],
                    json.dumps(boundary),
                    json.dumps(plan),
                ),
            )
        return record

    def latest_mission(self) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT id, created_at, boundary_json, plan_json FROM missions "
                "ORDER BY created_at DESC LIMIT 1"
            ).fetchone()
        if row is None:
            return None
        return {
            "id": row["id"],
            "created_at": row["created_at"],
            "boundary": json.loads(row["boundary_json"]),
            "plan": json.loads(row["plan_json"]),
        }

    def add_detection(self, values: dict[str, Any]) -> dict[str, Any]:
        record = {"id": str(uuid.uuid4()), "created_at": utc_now(), **values}
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO detections "
                "(id, created_at, latitude, longitude, pest_category, confidence, severity, source) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, 'manual_record')",
                (
                    record["id"],
                    record["created_at"],
                    record["latitude"],
                    record["longitude"],
                    record["pest_category"],
                    record["confidence"],
                    record["severity"],
                ),
            )
        return record

    def get_detection(self, detection_id: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM detections WHERE id = ?", (detection_id,)
            ).fetchone()
        return dict(row) if row else None

    def list_detections(self) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM detections ORDER BY created_at DESC LIMIT 500"
            ).fetchall()
        return [dict(row) for row in rows]

    def add_treatment_simulation(
        self, detection_id: str, result: dict[str, Any]
    ) -> dict[str, Any]:
        record = {
            "id": str(uuid.uuid4()),
            "detection_id": detection_id,
            "created_at": utc_now(),
            **result,
        }
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO treatment_simulations "
                "(id, detection_id, created_at, result_json) VALUES (?, ?, ?, ?)",
                (record["id"], detection_id, record["created_at"], json.dumps(result)),
            )
        return record

    def counts(self) -> dict[str, int]:
        with self._connect() as connection:
            detections = connection.execute("SELECT COUNT(*) FROM detections").fetchone()[0]
            treatments = connection.execute(
                "SELECT COUNT(*) FROM treatment_simulations"
            ).fetchone()[0]
        return {"manual_detection_records": detections, "treatment_simulations": treatments}
