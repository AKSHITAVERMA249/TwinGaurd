"""SQLite persistence for TwinGuard sensor readings, tick snapshots, alerts, and events."""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path
from typing import Any


class TwinGuardDB:
    """Thread-safe SQLite store for time-series readings, snapshots, alerts, and events."""

    def __init__(self, db_path: str | Path = "data/twinguard.db") -> None:
        self.db_path = Path(db_path)
        if str(self.db_path) != ":memory:":
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock, self._conn:
            if str(self.db_path) != ":memory:":
                self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS readings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts REAL NOT NULL,
                    asset_id TEXT NOT NULL,
                    part_id TEXT NOT NULL,
                    sensor_id TEXT NOT NULL,
                    value REAL NOT NULL,
                    unit TEXT NOT NULL,
                    quality TEXT NOT NULL,
                    quality_detail TEXT,
                    UNIQUE(asset_id, sensor_id, ts)
                )
                """
            )
            # Migrate older DBs missing quality_detail column
            cols = {
                r["name"]
                for r in self._conn.execute("PRAGMA table_info(readings)").fetchall()
            }
            if "quality_detail" not in cols:
                self._conn.execute("ALTER TABLE readings ADD COLUMN quality_detail TEXT")

            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_readings_sensor_ts ON readings (asset_id, sensor_id, ts)"
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_readings_asset_ts ON readings (asset_id, ts)"
            )

            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS ticks (
                    ts REAL NOT NULL,
                    asset_id TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    mode_reason TEXT NOT NULL,
                    active_scenarios TEXT NOT NULL,
                    replay_mae_degc REAL,
                    health_json TEXT NOT NULL,
                    part_statuses_json TEXT NOT NULL,
                    alerts_new_json TEXT NOT NULL,
                    alerts_active_json TEXT NOT NULL,
                    PRIMARY KEY (asset_id, ts)
                )
                """
            )

            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS alerts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts REAL NOT NULL,
                    asset_id TEXT NOT NULL,
                    part TEXT NOT NULL,
                    sensor TEXT NOT NULL,
                    level TEXT NOT NULL,
                    value REAL NOT NULL,
                    threshold REAL NOT NULL,
                    reason_code TEXT NOT NULL,
                    unit TEXT NOT NULL,
                    count INTEGER NOT NULL,
                    first_seen_ts REAL NOT NULL,
                    last_seen_ts REAL NOT NULL,
                    UNIQUE(asset_id, part, sensor, level, first_seen_ts)
                )
                """
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_alerts_ts ON alerts (asset_id, ts DESC)"
            )

            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts REAL NOT NULL,
                    asset_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    level TEXT,
                    part_id TEXT,
                    sensor_id TEXT,
                    detail TEXT NOT NULL
                )
                """
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_events_ts ON events (asset_id, ts)"
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS audit_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    wall_ts REAL NOT NULL,
                    sim_ts REAL NOT NULL,
                    action TEXT NOT NULL,
                    client_ip_hash TEXT NOT NULL,
                    outcome TEXT NOT NULL
                )
                """
            )

    def get_max_ts(self, asset_id: str) -> float | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT MAX(ts) AS max_ts FROM ticks WHERE asset_id = ?",
                (asset_id,),
            ).fetchone()
            if row and row["max_ts"] is not None:
                return float(row["max_ts"])
            row2 = self._conn.execute(
                "SELECT MAX(ts) AS max_ts FROM readings WHERE asset_id = ?",
                (asset_id,),
            ).fetchone()
            if row2 and row2["max_ts"] is not None:
                return float(row2["max_ts"])
            return None

    def insert_event(
        self,
        ts: float,
        asset_id: str,
        event_type: str,
        detail: str,
        level: str | None = None,
        part_id: str | None = None,
        sensor_id: str | None = None,
    ) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO events (ts, asset_id, event_type, level, part_id, sensor_id, detail) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (ts, asset_id, event_type, level, part_id, sensor_id, detail),
            )

    def insert_tick(self, payload: dict[str, Any]) -> None:
        """Persist tick metadata, sensor readings, and active alerts."""
        ts = float(payload["ts"])
        asset_id = str(payload["asset_id"])
        reading_rows: list[tuple[Any, ...]] = []
        part_statuses: dict[str, str] = {}
        for part_id, part_data in payload["parts"].items():
            part_statuses[part_id] = str(part_data["status"])
            for sensor_id, s in part_data["readings"].items():
                reading_rows.append(
                    (
                        ts,
                        asset_id,
                        part_id,
                        sensor_id,
                        float(s["value"]),
                        str(s["unit"]),
                        str(s["quality"]),
                        s.get("quality_detail"),
                    )
                )

        alert_rows: list[tuple[Any, ...]] = []
        for a in payload.get("alerts_active", []):
            alert_rows.append(
                (
                    ts,
                    asset_id,
                    str(a["part"]),
                    str(a["sensor"]),
                    str(a["level"]),
                    float(a["value"]),
                    float(a["threshold"]),
                    str(a["reason_code"]),
                    str(a["unit"]),
                    int(a["count"]),
                    float(a["first_seen_ts"]),
                    float(a["last_seen_ts"]),
                )
            )

        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO ticks
                (ts, asset_id, mode, mode_reason, active_scenarios, replay_mae_degc, health_json, part_statuses_json, alerts_new_json, alerts_active_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ts,
                    asset_id,
                    str(payload.get("mode", "simulation")),
                    str(payload.get("mode_reason", "")),
                    json.dumps(payload.get("active_scenarios", [])),
                    payload.get("replay_mae_degc"),
                    json.dumps(payload.get("health", {"score": 100.0, "factors": []})),
                    json.dumps(part_statuses),
                    json.dumps(payload.get("alerts_new", [])),
                    json.dumps(payload.get("alerts_active", [])),
                ),
            )
            if reading_rows:
                self._conn.executemany(
                    "INSERT OR REPLACE INTO readings (ts, asset_id, part_id, sensor_id, value, unit, quality, quality_detail) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    reading_rows,
                )
            if alert_rows:
                self._conn.executemany(
                    "INSERT OR REPLACE INTO alerts (ts, asset_id, part, sensor, level, value, threshold, reason_code, unit, count, first_seen_ts, last_seen_ts) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    alert_rows,
                )

    def query_snapshot(self, ts: float, asset_id: str) -> dict[str, Any] | None:
        """Rebuild exact WebSocket message shape at nearest persisted tick <= ts."""
        with self._lock:
            tick = self._conn.execute(
                "SELECT * FROM ticks WHERE asset_id = ? AND ts <= ? ORDER BY ts DESC LIMIT 1",
                (asset_id, ts),
            ).fetchone()
            if tick is None:
                return None

            snap_ts = float(tick["ts"])
            rows = self._conn.execute(
                "SELECT part_id, sensor_id, value, unit, quality, quality_detail FROM readings WHERE asset_id = ? AND ts = ?",
                (asset_id, snap_ts),
            ).fetchall()

        part_statuses: dict[str, str] = json.loads(tick["part_statuses_json"])
        parts: dict[str, dict[str, Any]] = {
            pid: {"status": st, "readings": {}} for pid, st in part_statuses.items()
        }
        for r in rows:
            pid = str(r["part_id"])
            if pid not in parts:
                parts[pid] = {"status": "NORMAL", "readings": {}}
            entry: dict[str, Any] = {
                "value": r["value"],
                "unit": r["unit"],
                "quality": r["quality"],
            }
            if r["quality_detail"] is not None:
                entry["quality_detail"] = r["quality_detail"]
            parts[pid]["readings"][str(r["sensor_id"])] = entry

        return {
            "ts": snap_ts,
            "mode": tick["mode"],
            "mode_reason": tick["mode_reason"],
            "asset_id": tick["asset_id"],
            "active_scenarios": json.loads(tick["active_scenarios"]),
            "replay_mae_degc": tick["replay_mae_degc"],
            "health": json.loads(tick["health_json"]),
            "parts": parts,
            "alerts_new": json.loads(tick["alerts_new_json"]),
            "alerts_active": json.loads(tick["alerts_active_json"]),
        }

    def query_timeline(
        self,
        asset_id: str,
        from_ts: float | None = None,
        to_ts: float | None = None,
    ) -> dict[str, Any]:
        """Return min_ts, max_ts, step_hint, and timeline markers in [from_ts, to_ts]."""
        with self._lock:
            bounds = self._conn.execute(
                "SELECT MIN(ts) AS min_ts, MAX(ts) AS max_ts, COUNT(*) AS cnt FROM ticks WHERE asset_id = ?",
                (asset_id,),
            ).fetchone()
            min_ts = float(bounds["min_ts"]) if bounds and bounds["min_ts"] is not None else None
            max_ts = float(bounds["max_ts"]) if bounds and bounds["max_ts"] is not None else None
            cnt = int(bounds["cnt"]) if bounds else 0
            step_hint = 300.0
            if min_ts is not None and max_ts is not None and cnt > 1:
                step_hint = max(1.0, (max_ts - min_ts) / (cnt - 1))

            clauses = ["asset_id = ?"]
            params: list[Any] = [asset_id]
            if from_ts is not None:
                clauses.append("ts >= ?")
                params.append(from_ts)
            if to_ts is not None:
                clauses.append("ts <= ?")
                params.append(to_ts)
            where_sql = " AND ".join(clauses)

            ev_rows = self._conn.execute(
                f"SELECT ts, event_type, level, part_id, sensor_id, detail FROM events WHERE {where_sql} ORDER BY ts ASC, id ASC",
                params,
            ).fetchall()

        return {
            "min_ts": min_ts,
            "max_ts": max_ts,
            "step_hint": round(step_hint, 3),
            "markers": [dict(r) for r in ev_rows],
        }

    def query_history(
        self,
        sensor: str,
        from_ts: float | None = None,
        to_ts: float | None = None,
        step: int = 200,
        asset_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Query sensor history, downsampled to at most `step` points."""
        max_points = max(1, min(2000, int(step)))
        clauses = ["sensor_id = ?"]
        params: list[Any] = [sensor]
        if asset_id is not None:
            clauses.append("asset_id = ?")
            params.append(asset_id)
        if from_ts is not None:
            clauses.append("ts >= ?")
            params.append(from_ts)
        if to_ts is not None:
            clauses.append("ts <= ?")
            params.append(to_ts)

        where_sql = " AND ".join(clauses)
        with self._lock:
            stats = self._conn.execute(
                f"SELECT COUNT(*) AS cnt, MIN(ts) AS min_ts, MAX(ts) AS max_ts FROM readings WHERE {where_sql}",
                params,
            ).fetchone()
            cnt = int(stats["cnt"])
            if cnt == 0:
                return []

            if cnt <= max_points or max_points == 1 or stats["max_ts"] == stats["min_ts"]:
                rows = self._conn.execute(
                    f"SELECT ts, value, unit, quality FROM readings WHERE {where_sql} ORDER BY ts ASC LIMIT ?",
                    [*params, max_points],
                ).fetchall()
                return [
                    {"ts": r["ts"], "value": r["value"], "unit": r["unit"], "quality": r["quality"]}
                    for r in rows
                ]

            min_ts = float(stats["min_ts"])
            span = float(stats["max_ts"]) - min_ts
            bucket_sql = f"""
                SELECT
                    AVG(ts) AS ts,
                    AVG(value) AS value,
                    MIN(unit) AS unit,
                    MIN(quality) AS quality
                FROM readings
                WHERE {where_sql}
                GROUP BY CAST(((ts - ?) / ?) * ? AS INTEGER)
                ORDER BY ts ASC
                LIMIT ?
            """
            rows = self._conn.execute(
                bucket_sql,
                [*params, min_ts, span, max_points - 1, max_points],
            ).fetchall()
        return [
            {"ts": round(float(r["ts"]), 4), "value": round(float(r["value"]), 4), "unit": r["unit"], "quality": r["quality"]}
            for r in rows
        ]

    def query_alerts(self, limit: int = 100, asset_id: str | None = None) -> list[dict[str, Any]]:
        """Return recent persisted alerts ordered newest-first."""
        with self._lock:
            if asset_id is not None:
                rows = self._conn.execute(
                    "SELECT ts, asset_id, part, sensor, level, value, threshold, reason_code, unit, count, first_seen_ts, last_seen_ts FROM alerts WHERE asset_id = ? ORDER BY ts DESC, id DESC LIMIT ?",
                    (asset_id, limit),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT ts, asset_id, part, sensor, level, value, threshold, reason_code, unit, count, first_seen_ts, last_seen_ts FROM alerts ORDER BY ts DESC, id DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        return [dict(r) for r in rows]

    def insert_audit(
        self,
        wall_ts: float,
        sim_ts: float,
        action: str,
        client_ip_hash: str,
        outcome: str,
    ) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO audit_log (wall_ts, sim_ts, action, client_ip_hash, outcome) VALUES (?, ?, ?, ?, ?)",
                (wall_ts, sim_ts, action, client_ip_hash, outcome),
            )

    def query_audit(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT wall_ts, sim_ts, action, client_ip_hash, outcome FROM audit_log ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def close(self) -> None:
        with self._lock:
            self._conn.close()
