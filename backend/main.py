"""FastAPI + WebSocket server for TwinGuard (security-hardened)."""

from __future__ import annotations

import asyncio
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from dataclasses import asdict
import hashlib
import logging
import os
from pathlib import Path
import secrets
import time
from typing import Any, Literal

from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend.db import TwinGuardDB
from backend.explain import build_rule_explanation
from backend.llm import GeminiReworder
from backend.notify import N8NNotifier
from backend.simulator import DataMode, SimulationConfig, TransformerSimulator
from backend.thermal import ThermalState, relative_ageing_rate

load_dotenv()
logger = logging.getLogger(__name__)

MAX_HISTORY_RANGE_S = 30.0 * 86400.0  # 30 days max query span
ID_PATTERN = r"^[a-zA-Z0-9_-]+$"


class ModeRequest(BaseModel):
    mode: DataMode
    reason: str = Field(default="API mode switch", min_length=1, max_length=200)


class ScenarioRequest(BaseModel):
    scenario: Literal[
        "overheat",
        "overload",
        "gas_spike",
        "arcing",
        "pd_burst",
        "bushing_degradation",
        "reset",
    ]


class RateLimiter:
    """Sliding 60-second per-IP rate limiter."""

    def __init__(self, max_per_min: int = 120) -> None:
        self.max_per_min = max(1, max_per_min)
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, client_key: str) -> bool:
        now = time.monotonic()
        q = self._hits[client_key]
        cutoff = now - 60.0
        while q and q[0] < cutoff:
            q.popleft()
        if len(q) >= self.max_per_min:
            return False
        q.append(now)
        return True


class ConnectionManager:
    def __init__(self, max_connections: int = 20) -> None:
        self.max_connections = max(1, max_connections)
        self.active: set[WebSocket] = set()

    async def connect(self, ws: WebSocket) -> bool:
        if len(self.active) >= self.max_connections:
            await ws.close(code=1008, reason="WebSocket connection limit reached")
            return False
        await ws.accept()
        self.active.add(ws)
        return True

    def disconnect(self, ws: WebSocket) -> None:
        self.active.discard(ws)

    async def broadcast(self, payload: dict[str, Any]) -> None:
        dead: list[WebSocket] = []
        for ws in list(self.active):
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.active.discard(ws)


def _hash_ip(ip: str) -> str:
    return hashlib.sha256(ip.encode("utf-8")).hexdigest()[:16]


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def create_app(
    db_path: str | None = None,
    tick_interval_s: float | None = None,
    initial_mode: DataMode | None = None,
    control_api_key: str | None = None,
    deploy_mode: str | None = None,
    rate_limit_per_min: int | None = None,
    max_ws_connections: int | None = None,
    allowed_origins: list[str] | None = None,
    scenario_auto_expire_s: float | None = None,
) -> FastAPI:
    data_dir = os.getenv("DATA_DIR", "data").strip() or "data"
    resolved_db = db_path or os.getenv("TWINGUARD_DB_PATH") or str(Path(data_dir) / "twinguard.db")
    resolved_tick = tick_interval_s if tick_interval_s is not None else float(os.getenv("TWINGUARD_TICK_S", "2.0"))
    resolved_mode: DataMode = initial_mode or os.getenv("TWINGUARD_MODE", "simulation")  # type: ignore[assignment]
    resolved_deploy = (deploy_mode if deploy_mode is not None else os.getenv("DEPLOY_MODE", "local")).strip().lower()
    resolved_key = (control_api_key if control_api_key is not None else os.getenv("CONTROL_API_KEY", "")).strip()
    resolved_rate = rate_limit_per_min if rate_limit_per_min is not None else int(os.getenv("RATE_LIMIT_PER_MIN", "120"))
    resolved_ws_cap = max_ws_connections if max_ws_connections is not None else int(os.getenv("MAX_WS_CONNECTIONS", "20"))
    if scenario_auto_expire_s is not None:
        resolved_expire = scenario_auto_expire_s
    elif resolved_deploy == "public":
        resolved_expire = float(os.getenv("SCENARIO_AUTO_EXPIRE_S", "300"))
    else:
        resolved_expire = None

    if allowed_origins is None:
        raw_origins = os.getenv("ALLOWED_ORIGINS") or os.getenv("CORS_ORIGINS") or "http://localhost:5173,http://127.0.0.1:5173"
        origins = [o.strip() for o in raw_origins.split(",") if o.strip()]
    else:
        origins = list(allowed_origins)

    if resolved_deploy == "public":
        origins = [o for o in origins if o != "*"]

    db = TwinGuardDB(resolved_db)
    sim = TransformerSimulator(
        config=SimulationConfig(
            real_tick_s=resolved_tick,
            initial_mode=resolved_mode,
        )
    )
    sim.scenarios.auto_expire_s = resolved_expire
    # Restore monotonic timestamp & thermal state across restarts
    max_ts = db.get_max_ts(sim.asset.id)
    if max_ts is not None:
        sim.sim_time_s = max_ts
        last_snap = db.query_snapshot(ts=max_ts, asset_id=sim.asset.id)
        if last_snap is not None:
            parts = last_snap.get("parts", {})
            top_oil = parts.get("tank", {}).get("readings", {}).get("top_oil_temp", {}).get("value")
            hotspot = parts.get("winding_hv", {}).get("readings", {}).get("hotspot_temp", {}).get("value")
            lol = parts.get("winding_hv", {}).get("readings", {}).get("loss_of_life_hours", {}).get("value", 0.0)
            if top_oil is not None and hotspot is not None:
                sim.thermal_state = ThermalState(
                    theta_top_oil=float(top_oil),
                    d_theta_h=max(0.0, float(hotspot) - float(top_oil)),
                    theta_h=float(hotspot),
                    ageing_rate=relative_ageing_rate(float(hotspot), sim.thermal_params),
                    loss_of_life_hours=float(lol),
                    elapsed_s=max_ts,
                )

    ws_manager = ConnectionManager(max_connections=resolved_ws_cap)
    rate_limiter = RateLimiter(max_per_min=resolved_rate)
    reworder = GeminiReworder()
    notifier = N8NNotifier()
    prev_alert_keys: set[tuple[str, str, str]] = set()
    prev_mode = sim.mode

    def _record_tick_events(payload: dict[str, Any]) -> None:
        nonlocal prev_alert_keys, prev_mode
        ts = float(payload["ts"])
        asset_id = str(payload["asset_id"])
        curr_mode = str(payload["mode"])
        if curr_mode != prev_mode:
            db.insert_event(
                ts=ts,
                asset_id=asset_id,
                event_type="mode_change",
                detail=f"{prev_mode} -> {curr_mode}: {payload['mode_reason']}",
            )
            prev_mode = curr_mode

        curr_keys = {
            (str(a["part"]), str(a["sensor"]), str(a["level"]))
            for a in payload.get("alerts_active", [])
        }
        for part, sensor, level in sorted(curr_keys - prev_alert_keys):
            db.insert_event(
                ts=ts,
                asset_id=asset_id,
                event_type="alert_start",
                level=level,
                part_id=part,
                sensor_id=sensor,
                detail=f"{level} on {part}.{sensor}",
            )
        for part, sensor, level in sorted(prev_alert_keys - curr_keys):
            db.insert_event(
                ts=ts,
                asset_id=asset_id,
                event_type="alert_clear",
                level=level,
                part_id=part,
                sensor_id=sensor,
                detail=f"Cleared {level} on {part}.{sensor}",
            )
        prev_alert_keys = curr_keys

    async def _tick_loop() -> None:
        while True:
            try:
                payload = await sim.step_tick()
                db.insert_tick(payload)
                _record_tick_events(payload)
                if notifier.enabled and payload.get("alerts_new"):
                    asyncio.create_task(notifier.notify_tick(payload))
                await ws_manager.broadcast(payload)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Error in simulation tick loop")
            await asyncio.sleep(sim.config.real_tick_s)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if db.get_max_ts(sim.asset.id) is None:
            # Seed ~75 simulated minutes (15 ticks) including a brief arcing fault so timeline/alerts are non-empty
            saved_mode = sim.mode
            saved_reason = sim.mode_reason
            sim.set_mode("simulation", reason="Seeded demo history (initial boot)")
            for idx in range(15):
                if idx == 5:
                    sim.trigger_scenario("arcing")
                    db.insert_event(
                        ts=sim.sim_time_s + 300.0,
                        asset_id=sim.asset.id,
                        event_type="scenario_start",
                        detail="Seeded demo: arcing",
                    )
                elif idx == 9:
                    sim.trigger_scenario("reset")
                    db.insert_event(
                        ts=sim.sim_time_s + 300.0,
                        asset_id=sim.asset.id,
                        event_type="scenario_stop",
                        detail="Seeded demo: reset",
                    )
                tick_payload = await sim.step_tick()
                tick_payload["mode_reason"] = "Seeded demo history (initial boot)"
                db.insert_tick(tick_payload)
                _record_tick_events(tick_payload)
            sim.set_mode(saved_mode, reason=saved_reason)
        else:
            initial = await sim.step_tick()
            db.insert_tick(initial)
            _record_tick_events(initial)
        task = asyncio.create_task(_tick_loop())
        try:
            yield
        finally:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
            db.close()

    app = FastAPI(title="TwinGuard API", version="0.6.0", lifespan=lifespan)
    app.state.sim = sim
    app.state.db = db
    app.state.ws_manager = ws_manager

    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "X-API-Key"],
    )

    @app.middleware("http")
    async def security_and_rate_limit_middleware(request: Request, call_next):
        ip = _client_ip(request)
        if not rate_limiter.allow(ip):
            return JSONResponse(status_code=429, content={"detail": "Rate limit exceeded"})
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        return response

    @app.exception_handler(Exception)
    async def generic_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(status_code=500, content={"detail": "Internal server error"})

    def _authorize_control(request: Request, action: str, x_api_key: str | None) -> None:
        ip_hash = _hash_ip(_client_ip(request))
        if resolved_key:
            if not x_api_key or not secrets.compare_digest(x_api_key, resolved_key):
                db.insert_audit(time.time(), sim.sim_time_s, action, ip_hash, "rejected_401")
                raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key")
        elif resolved_deploy == "public":
            db.insert_audit(time.time(), sim.sim_time_s, action, ip_hash, "rejected_403_public")
            raise HTTPException(
                status_code=403,
                detail="Control endpoints are disabled in public mode without CONTROL_API_KEY",
            )
        db.insert_audit(time.time(), sim.sim_time_s, action, ip_hash, "allowed")

    def _validate_range(from_ts: float | None, to_ts: float | None) -> None:
        if from_ts is not None and to_ts is not None:
            if to_ts < from_ts:
                raise HTTPException(status_code=400, detail="'to' must be >= 'from'")
            if (to_ts - from_ts) > MAX_HISTORY_RANGE_S:
                raise HTTPException(
                    status_code=400,
                    detail=f"Requested range exceeds maximum {int(MAX_HISTORY_RANGE_S)}s",
                )

    @app.get("/health")
    async def get_health() -> dict[str, Any]:
        return {
            "status": "ok",
            "asset_id": sim.asset.id,
            "mode": sim.mode,
            "mode_reason": sim.mode_reason,
            "tick_count": sim.tick_count,
            "replay_mae_degc": sim.replay.get_mae(),
            "deploy_mode": resolved_deploy,
            "control_required": bool(resolved_key or resolved_deploy == "public"),
        }

    @app.post("/control/verify")
    async def post_control_verify(
        request: Request,
        x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    ) -> dict[str, Any]:
        _authorize_control(request, "control:verify", x_api_key)
        return {"unlocked": True}

    @app.get("/assets")
    async def list_assets() -> list[dict[str, Any]]:
        return [
            {
                "id": a.id,
                "name": a.name,
                "asset_type": a.asset_type,
                "status": a.status,
            }
            for a in sim.registry.list_assets()
        ]

    @app.get("/assets/{asset_id}")
    async def get_asset(asset_id: str) -> dict[str, Any]:
        try:
            asset = sim.registry.get(asset_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return {
            "id": asset.id,
            "name": asset.name,
            "asset_type": asset.asset_type,
            "status": asset.status,
            "parts": [asdict(p) for p in asset.parts],
            "sensors": [asdict(s) for s in asset.sensors],
            "scenarios": [asdict(sc) for sc in asset.scenarios],
        }

    @app.get("/state")
    async def get_state() -> dict[str, Any]:
        if sim._last_payload is None:
            payload = await sim.step_tick()
            db.insert_tick(payload)
            return payload
        return sim._last_payload

    @app.get("/history")
    async def get_history(
        sensor: str = Query(..., min_length=1, max_length=64, pattern=ID_PATTERN),
        from_ts: float | None = Query(None, alias="from", ge=0.0),
        to_ts: float | None = Query(None, alias="to", ge=0.0),
        step: int = Query(200, ge=1, le=2000),
        asset_id: str | None = Query(None, min_length=1, max_length=64, pattern=ID_PATTERN),
    ) -> dict[str, Any]:
        _validate_range(from_ts, to_ts)
        points = db.query_history(
            sensor=sensor,
            from_ts=from_ts,
            to_ts=to_ts,
            step=step,
            asset_id=asset_id,
        )
        return {
            "sensor": sensor,
            "count": len(points),
            "step": step,
            "points": points,
        }

    @app.get("/alerts")
    async def get_alerts(
        limit: int = Query(100, ge=1, le=1000),
        asset_id: str | None = Query(None, min_length=1, max_length=64, pattern=ID_PATTERN),
    ) -> dict[str, Any]:
        items = db.query_alerts(limit=limit, asset_id=asset_id)
        return {"count": len(items), "alerts": items}

    @app.get("/snapshot")
    async def get_snapshot(
        ts: float = Query(..., ge=0.0, description="Target timestamp"),
        asset_id: str | None = Query(None, min_length=1, max_length=64, pattern=ID_PATTERN),
    ) -> dict[str, Any]:
        target_asset = asset_id or sim.asset.id
        snap = db.query_snapshot(ts=ts, asset_id=target_asset)
        if snap is None:
            raise HTTPException(
                status_code=404,
                detail=f"No snapshot available for asset '{target_asset}' at or before ts={ts}",
            )
        return snap

    @app.get("/timeline")
    async def get_timeline(
        from_ts: float | None = Query(None, alias="from", ge=0.0),
        to_ts: float | None = Query(None, alias="to", ge=0.0),
        asset_id: str | None = Query(None, min_length=1, max_length=64, pattern=ID_PATTERN),
    ) -> dict[str, Any]:
        _validate_range(from_ts, to_ts)
        target_asset = asset_id or sim.asset.id
        return db.query_timeline(asset_id=target_asset, from_ts=from_ts, to_ts=to_ts)

    @app.get("/explain")
    async def get_explain(
        part_id: str = Query("overall", min_length=1, max_length=64, pattern=ID_PATTERN),
        ts: float | None = Query(None, ge=0.0, description="Optional historical timestamp"),
    ) -> dict[str, Any]:
        state = (
            db.query_snapshot(ts=ts, asset_id=sim.asset.id)
            if ts is not None
            else sim._last_payload
        )
        if state is None:
            raise HTTPException(
                status_code=404,
                detail=f"No state available for ts={ts}",
            )
        try:
            exp = build_rule_explanation(part_id=part_id, state=state)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return await reworder.reword(exp)

    @app.post("/mode")
    async def post_mode(
        req: ModeRequest,
        request: Request,
        x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    ) -> dict[str, Any]:
        _authorize_control(request, f"mode:{req.mode}", x_api_key)
        old_mode = sim.mode
        try:
            sim.set_mode(req.mode, reason=req.reason)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if req.mode != old_mode:
            db.insert_event(
                ts=sim.sim_time_s,
                asset_id=sim.asset.id,
                event_type="mode_change",
                detail=f"{old_mode} -> {req.mode}: {req.reason}",
            )
        return {"mode": sim.mode, "mode_reason": sim.mode_reason}

    @app.post("/scenario")
    async def post_scenario(
        req: ScenarioRequest,
        request: Request,
        x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    ) -> dict[str, Any]:
        _authorize_control(request, f"scenario:{req.scenario}", x_api_key)
        try:
            active = sim.trigger_scenario(req.scenario)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        ev_type = "scenario_stop" if req.scenario == "reset" else "scenario_start"
        db.insert_event(
            ts=sim.sim_time_s,
            asset_id=sim.asset.id,
            event_type=ev_type,
            detail=f"Scenario {req.scenario}",
        )
        return {"scenario": req.scenario, "active_scenarios": active}

    @app.websocket("/ws")
    async def websocket_endpoint(ws: WebSocket) -> None:
        accepted = await ws_manager.connect(ws)
        if not accepted:
            return
        try:
            if sim._last_payload is not None:
                await ws.send_json(sim._last_payload)
            while True:
                await ws.receive_text()
        except WebSocketDisconnect:
            ws_manager.disconnect(ws)
        except Exception:
            ws_manager.disconnect(ws)

    # Serve built frontend/dist at "/" with SPA fallback AFTER all API/WS routes
    dist_dir = Path(__file__).resolve().parent.parent / "frontend" / "dist"
    index_html = dist_dir / "index.html"
    if index_html.exists():
        static_dir = dist_dir / "static"
        if static_dir.exists():
            app.mount("/static", StaticFiles(directory=str(static_dir)), name="frontend-static")
        models_dir = dist_dir / "models"
        if models_dir.exists():
            app.mount("/models", StaticFiles(directory=str(models_dir)), name="frontend-models")

        @app.get("/{full_path:path}")
        async def spa_fallback(full_path: str) -> FileResponse:
            candidate = (dist_dir / full_path).resolve()
            if full_path and candidate.is_file() and str(candidate).startswith(str(dist_dir.resolve())):
                return FileResponse(str(candidate))
            return FileResponse(str(index_html))

    return app


app = create_app()
