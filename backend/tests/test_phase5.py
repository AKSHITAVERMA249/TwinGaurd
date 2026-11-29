"""Phase 5 backend tests: /snapshot, /timeline markers, and restart persistence."""

from __future__ import annotations

from pathlib import Path
from fastapi.testclient import TestClient

from backend.main import create_app


def test_snapshot_start_middle_end_out_of_range_and_exact_match(tmp_path: Path) -> None:
    db_file = tmp_path / "snap.db"
    app = create_app(db_path=str(db_file), tick_interval_s=5.0, initial_mode="simulation")
    with TestClient(app) as client:
        db = app.state.db
        sim = app.state.sim
        # Seed 3 deterministic ticks manually via sim
        import asyncio
        t1 = asyncio.run(sim.step_tick())
        db.insert_tick(t1)
        t2 = asyncio.run(sim.step_tick())
        db.insert_tick(t2)
        t3 = asyncio.run(sim.step_tick())
        db.insert_tick(t3)

        # Out-of-range before first tick
        r_oor = client.get("/snapshot", params={"ts": 1.0})
        assert r_oor.status_code == 404

        # Start, middle (between t1 and t2 -> snaps to t1), and end
        r1 = client.get("/snapshot", params={"ts": t1["ts"]})
        assert r1.status_code == 200
        assert r1.json() == t1

        r_mid = client.get("/snapshot", params={"ts": t1["ts"] + 10.0})
        assert r_mid.status_code == 200
        assert r_mid.json() == t1

        r3 = client.get("/snapshot", params={"ts": t3["ts"] + 100.0})
        assert r3.status_code == 200
        assert r3.json() == t3


def test_timeline_markers_and_restart_persistence(tmp_path: Path) -> None:
    db_file = tmp_path / "restart.db"

    app1 = create_app(db_path=str(db_file), tick_interval_s=5.0, initial_mode="simulation")
    with TestClient(app1) as client1:
        s1 = client1.get("/state").json()
        first_ts = s1["ts"]

        assert client1.post("/scenario", json={"scenario": "arcing"}).status_code == 200
        assert client1.post("/mode", json={"mode": "replay", "reason": "test"}).status_code == 200

        tl = client1.get("/timeline").json()
        types = {m["event_type"] for m in tl["markers"]}
        assert "scenario_start" in types
        assert "mode_change" in types

        # Restart app on the same SQLite DB -> ts must continue monotonically
    app2 = create_app(db_path=str(db_file), tick_interval_s=5.0, initial_mode="simulation")
    with TestClient(app2) as client2:
        s2 = client2.get("/state").json()
        assert s2["ts"] > first_ts
        # Old snapshot from first run still accessible
        snap = client2.get("/snapshot", params={"ts": first_ts})
        assert snap.status_code == 200
        assert snap.json()["ts"] == first_ts


def test_fresh_db_seeds_demo_history_and_markers(tmp_path: Path) -> None:
    app = create_app(db_path=str(tmp_path / "fresh_seed.db"), tick_interval_s=5.0, initial_mode="simulation")
    with TestClient(app) as client:
        tl = client.get("/timeline").json()
        assert tl["min_ts"] is not None
        assert tl["max_ts"] > tl["min_ts"]
        types = {m["event_type"] for m in tl["markers"]}
        assert "scenario_start" in types
        assert "alert_start" in types
        alerts = client.get("/alerts").json()
        assert alerts["count"] >= 1
