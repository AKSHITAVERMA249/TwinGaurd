"""Unit tests for SQLite downsampling, FastAPI endpoints, and WebSocket schema."""

from __future__ import annotations

from pathlib import Path
from fastapi.testclient import TestClient

from backend.db import TwinGuardDB
from backend.main import create_app


def test_history_downsampling_returns_at_most_step_points(tmp_path: Path) -> None:
    db = TwinGuardDB(tmp_path / "test.db")
    for i in range(500):
        db.insert_tick(
            {
                "ts": float(i * 10),
                "asset_id": "tx-33-11-01",
                "parts": {
                    "tank": {
                        "status": "NORMAL",
                        "readings": {
                            "top_oil_temp": {
                                "value": 50.0 + (i % 20),
                                "unit": "degC",
                                "quality": "COMPUTED",
                            }
                        },
                    }
                },
                "alerts_active": [],
            }
        )

    pts = db.query_history("top_oil_temp", from_ts=0.0, to_ts=5000.0, step=50)
    assert 1 <= len(pts) <= 50
    db.close()


def test_history_no_duplicate_ts_on_repeated_insert(tmp_path: Path) -> None:
    db = TwinGuardDB(tmp_path / "dedup.db")
    tick = {
        "ts": 300.0,
        "asset_id": "tx-33-11-01",
        "parts": {
            "tank": {
                "status": "NORMAL",
                "readings": {
                    "top_oil_temp": {
                        "value": 55.5,
                        "unit": "degC",
                        "quality": "COMPUTED",
                    }
                },
            }
        },
        "alerts_active": [],
    }
    db.insert_tick(tick)
    db.insert_tick(tick)

    pts = db.query_history("top_oil_temp", step=50)
    assert len(pts) == 1
    assert pts[0]["ts"] == 300.0
    db.close()


def test_rest_endpoints_and_websocket_schema(tmp_path: Path) -> None:
    app = create_app(db_path=str(tmp_path / "api_test.db"), tick_interval_s=0.5, initial_mode="simulation")
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200

        assets = client.get("/assets").json()
        assert any(a["id"] == "tx-33-11-01" for a in assets)
        assert any(a["status"] == "coming_soon" for a in assets)

        asset_detail = client.get("/assets/tx-33-11-01").json()
        assert len(asset_detail["parts"]) >= 10
        assert len(asset_detail["sensors"]) >= 20

        state = client.get("/state").json()
        assert state["asset_id"] == "tx-33-11-01"

        mode_resp = client.post("/mode", json={"mode": "replay", "reason": "test"})
        assert mode_resp.status_code == 200
        assert mode_resp.json()["mode"] == "replay"

        scen_resp = client.post("/scenario", json={"scenario": "pd_burst"})
        assert scen_resp.status_code == 200
        assert "pd_burst" in scen_resp.json()["active_scenarios"]

        hist = client.get("/history", params={"sensor": "top_oil_temp", "step": 20}).json()
        assert hist["sensor"] == "top_oil_temp"
        assert hist["count"] <= 20

        alerts = client.get("/alerts").json()
        assert "alerts" in alerts

        with client.websocket_connect("/ws") as ws:
            msg = ws.receive_json()
            for key in (
                "ts",
                "mode",
                "mode_reason",
                "asset_id",
                "health",
                "parts",
                "alerts_new",
                "alerts_active",
            ):
                assert key in msg
            assert "score" in msg["health"]
            assert "factors" in msg["health"]
            sample_reading = msg["parts"]["tank"]["readings"]["top_oil_temp"]
            assert set(["value", "unit", "quality"]).issubset(sample_reading.keys())
            assert sample_reading["quality"] in ("LIVE", "REPLAY", "SIMULATED", "COMPUTED")
