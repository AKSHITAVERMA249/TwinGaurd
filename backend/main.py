"""FastAPI + WebSocket server for TwinGuard."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from dataclasses import asdict
import logging
import os
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from backend.db import TwinGuardDB
from backend.explain import build_rule_explanation
from backend.llm import GeminiReworder
from backend.notify import N8NNotifier
from backend.simulator import DataMode, SimulationConfig, TransformerSimulator

load_dotenv()
logger = logging.getLogger(__name__)


class ModeRequest(BaseModel):
    mode: DataMode
    reason: str = "API mode switch"


class ScenarioRequest(BaseModel):
    scenario: str


class ConnectionManager:
    def __init__(self) -> None:
        self.active: set[WebSocket] = set()

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self.active.add(ws)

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


def create_app(
    db_path: str | None = None,
    tick_interval_s: float | None = None,
    initial_mode: DataMode | None = None,
) -> FastAPI:
    resolved_db = db_path or os.getenv("TWINGUARD_DB_PATH", "data/twinguard.db")
    resolved_tick = tick_interval_s if tick_interval_s is not None else float(os.getenv("TWINGUARD_TICK_S", "2.0"))
    resolved_mode: DataMode = initial_mode or os.getenv("TWINGUARD_MODE", "simulation")  # type: ignore[assignment]

    db = TwinGuardDB(resolved_db)
    sim = TransformerSimulator(
        config=SimulationConfig(
            real_tick_s=resolved_tick,
            initial_mode=resolved_mode,
        )
    )
    # Restore monotonic timestamp across restarts
    max_ts = db.get_max_ts(sim.asset.id)
    if max_ts is not None:
        sim.sim_time_s = max_ts

    ws_manager = ConnectionManager()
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
        # Produce an initial tick immediately so /state is populated on startup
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

    app = FastAPI(title="TwinGuard API", version="0.2.0", lifespan=lifespan)
    app.state.sim = sim
    app.state.db = db
    app.state.ws_manager = ws_manager

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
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
        }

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
        sensor: str = Query(..., description="Sensor ID"),
        from_ts: float | None = Query(None, alias="from"),
        to_ts: float | None = Query(None, alias="to"),
        step: int = Query(200, ge=1, le=2000),
        asset_id: str | None = Query(None),
    ) -> dict[str, Any]:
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
        asset_id: str | None = Query(None),
    ) -> dict[str, Any]:
        items = db.query_alerts(limit=limit, asset_id=asset_id)
        return {"count": len(items), "alerts": items}

    @app.get("/snapshot")
    async def get_snapshot(
        ts: float = Query(..., description="Target timestamp"),
        asset_id: str | None = Query(None),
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
        from_ts: float | None = Query(None, alias="from"),
        to_ts: float | None = Query(None, alias="to"),
        asset_id: str | None = Query(None),
    ) -> dict[str, Any]:
        target_asset = asset_id or sim.asset.id
        return db.query_timeline(asset_id=target_asset, from_ts=from_ts, to_ts=to_ts)

    @app.get("/explain")
    async def get_explain(
        part_id: str = Query("overall", description="Part ID or 'overall'"),
        ts: float | None = Query(None, description="Optional historical timestamp"),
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
    async def post_mode(req: ModeRequest) -> dict[str, Any]:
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
    async def post_scenario(req: ScenarioRequest) -> dict[str, Any]:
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
        await ws_manager.connect(ws)
        try:
            if sim._last_payload is not None:
                await ws.send_json(sim._last_payload)
            while True:
                # Keep connection open; client may send ping/text
                await ws.receive_text()
        except WebSocketDisconnect:
            ws_manager.disconnect(ws)
        except Exception:
            ws_manager.disconnect(ws)

    return app


app = create_app()
