"""Security hardening tests: auth, rate limiting, query caps, error sanitization, audit log."""

from __future__ import annotations

from pathlib import Path
from fastapi.testclient import TestClient

from backend.main import create_app


def test_control_endpoints_require_api_key_and_audit(tmp_path: Path) -> None:
    app = create_app(
        db_path=str(tmp_path / "sec_auth.db"),
        tick_interval_s=5.0,
        control_api_key="super-secret-key",
        deploy_mode="public",
    )
    with TestClient(app) as client:
        # Read endpoints remain open
        assert client.get("/health").status_code == 200
        assert client.get("/state").status_code == 200

        # Rejected without key
        r_no = client.post("/scenario", json={"scenario": "arcing"})
        assert r_no.status_code == 401

        # Rejected with wrong key
        r_bad = client.post("/mode", json={"mode": "replay"}, headers={"X-API-Key": "wrong"})
        assert r_bad.status_code == 401

        # Accepted with valid key
        r_ok = client.post(
            "/scenario",
            json={"scenario": "arcing"},
            headers={"X-API-Key": "super-secret-key"},
        )
        assert r_ok.status_code == 200

        # Audit log recorded both attempts without storing the key
        audits = app.state.db.query_audit(limit=10)
        assert len(audits) == 3
        outcomes = [a["outcome"] for a in audits]
        assert "allowed" in outcomes
        assert "rejected_401" in outcomes
        assert all("super-secret-key" not in str(a) for a in audits)


def test_public_mode_disables_control_when_key_unset(tmp_path: Path) -> None:
    app = create_app(
        db_path=str(tmp_path / "sec_pub.db"),
        tick_interval_s=5.0,
        control_api_key="",
        deploy_mode="public",
    )
    with TestClient(app) as client:
        r = client.post("/scenario", json={"scenario": "overheat"})
        assert r.status_code == 403


def test_rate_limit_triggers_429(tmp_path: Path) -> None:
    app = create_app(
        db_path=str(tmp_path / "sec_rl.db"),
        tick_interval_s=5.0,
        rate_limit_per_min=3,
    )
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/health").status_code == 200
        assert client.get("/health").status_code == 200
        r4 = client.get("/health")
        assert r4.status_code == 429
        assert r4.json()["detail"] == "Rate limit exceeded"


def test_oversize_history_range_and_security_headers(tmp_path: Path) -> None:
    app = create_app(db_path=str(tmp_path / "sec_range.db"), tick_interval_s=5.0)
    with TestClient(app) as client:
        r = client.get(
            "/history",
            params={"sensor": "top_oil_temp", "from": 0.0, "to": 40.0 * 86400.0},
        )
        assert r.status_code == 400
        assert r.headers.get("X-Content-Type-Options") == "nosniff"
        assert r.headers.get("X-Frame-Options") == "DENY"


def test_unhandled_error_leaks_no_stack_trace(tmp_path: Path) -> None:
    app = create_app(db_path=str(tmp_path / "sec_err.db"), tick_interval_s=5.0)

    @app.get("/_boom_test")
    async def boom():
        raise RuntimeError("secret internal path /var/secrets/db")

    # Ensure test route is evaluated before any SPA catch-all route
    app.router.routes.insert(0, app.router.routes.pop())

    with TestClient(app, raise_server_exceptions=False) as client:
        r = client.get("/_boom_test")
        assert r.status_code == 500
        assert r.json() == {"detail": "Internal server error"}
        assert "RuntimeError" not in r.text
        assert "Traceback" not in r.text
        assert "/var/secrets" not in r.text


def test_control_verify_and_scenario_auto_expire(tmp_path: Path) -> None:
    import time as _time
    from backend.scenarios import ScenarioManager

    # Locked/unlocked via /control/verify
    app = create_app(
        db_path=str(tmp_path / "sec_verify.db"),
        tick_interval_s=5.0,
        control_api_key="demo-key",
        deploy_mode="public",
    )
    with TestClient(app) as client:
        h = client.get("/health").json()
        assert h["deploy_mode"] == "public"
        assert h["control_required"] is True

        assert client.post("/control/verify", headers={"X-API-Key": "wrong"}).status_code == 401
        assert client.post("/control/verify", headers={"X-API-Key": "demo-key"}).status_code == 200

    # Auto-expiry in ScenarioManager
    sm = ScenarioManager(ramp_in_per_min=1.0, ramp_out_per_min=1.0, auto_expire_s=0.05)
    sm.trigger("arcing")
    mods1 = sm.step(1.0)
    assert mods1.pd_boost_pc > 0.0
    _time.sleep(0.06)
    mods2 = sm.step(1.0)
    assert mods2.pd_boost_pc == 0.0
    assert sm.active_names() == []
