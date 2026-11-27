# TwinGuard API Contract (Phase 2)

Base URL (local dev): `http://127.0.0.1:8000`
WebSocket URL: `ws://127.0.0.1:8000/ws`

## Data Modes, Quality Tags & Time Axis (`ts`)
- **Time Axis (`ts`)**:
  - `ts` is a monotonically increasing float (seconds) persisted in SQLite (`ticks.ts`).
  - On backend startup, `sim.sim_time_s` is initialized from `MAX(ts)` in SQLite so timestamps remain strictly monotonic across restarts.
  - In `simulation` mode, `ts` advances by `sim_minutes_per_tick * 60` s per tick (default `300.0` s = 5 simulated minutes per 2s real tick).
  - In `live` and `replay` modes, `ts` continues on the same monotonic axis while the UI displays both the simulation/stream `ts` and the wall-clock timestamp.
- **Modes**: `live`, `replay`, `simulation`.
  - `live`: Open-Meteo ambient temperature + NESO GB national demand (**PROXY** mapped to `load_pu` in `[0.4, 1.1]` p.u., polled every 60s and interpolated). Auto-falls back to `replay` on error.
  - `replay`: ETT (`ETTh1.csv`) load (`HUFL`) and oil temperature (`OT`), with cumulative MAE (`replay_mae_degc`) between modeled top-oil and real `OT`.
  - `simulation`: Synthetic diurnal load & ambient profile, driven by fault scenarios.
- **Quality tags**: `LIVE` | `REPLAY` | `SIMULATED` | `COMPUTED`.
  - Computed sensors (`top_oil_temp`, `hotspot_temp`, `ageing_rate`, `loss_of_life_hours`) carry `quality: "COMPUTED"` and `quality_detail: "COMPUTED (from <LIVE|REPLAY|SIMULATED>)"`.

---

## REST Endpoints

### `GET /health`
Returns server and simulator status:
```json
{
  "status": "ok",
  "asset_id": "tx-33-11-01",
  "mode": "simulation",
  "mode_reason": "Initial mode",
  "tick_count": 12,
  "replay_mae_degc": null
}
```

### `GET /assets`
Returns registered assets:
```json
[
  {"id": "tx-33-11-01", "name": "33/11 kV Power Transformer (ONAN)", "asset_type": "power_transformer", "status": "active"},
  {"id": "gen-sync-01", "name": "Synchronous Generator (Coming Soon)", "asset_type": "generator", "status": "coming_soon"}
]
```

### `GET /assets/{asset_id}`
Returns full asset configuration (`parts[]`, `sensors[]`, `scenarios[]`). Returns `404` if unknown.

### `GET /state`
Returns the latest tick payload (identical schema to `/ws` message).

### `GET /history?sensor=<id>&from=<ts>&to=<ts>&step=<N>&asset_id=<id>`
Query downsampled time-series history from SQLite (`step` in `1..2000`, default `200`).
```json
{
  "sensor": "top_oil_temp",
  "count": 42,
  "step": 200,
  "points": [
    {"ts": 300.0, "value": 52.14, "unit": "degC", "quality": "COMPUTED"}
  ]
}
```

### `GET /alerts?limit=100&asset_id=`
Returns recent persisted alerts newest-first:
```json
{
  "count": 1,
  "alerts": [
    {
      "ts": 1200.0,
      "asset_id": "tx-33-11-01",
      "part": "bushing_hv_1",
      "sensor": "pd_apparent_charge",
      "level": "CRITICAL",
      "value": 1250.4,
      "threshold": 1000.0,
      "reason_code": "BUSHING_HV_PD_APPARENT_CHARGE_CRITICAL",
      "unit": "pC",
      "count": 1,
      "first_seen_ts": 1200.0,
      "last_seen_ts": 1200.0
    }
  ]
}
```

### `GET /snapshot?ts=<t>&asset_id=`
Rebuilds and returns the exact `/ws` JSON message shape from persisted SQLite `ticks`, `readings`, and `alerts` at the nearest tick `<= ts` (no physics recomputation). Returns `404` if `ts` is earlier than the first persisted tick.

### `GET /timeline?from=&to=&asset_id=`
Returns timeline bounds and persisted event markers (`alert_start`, `alert_clear`, `scenario_start`, `scenario_stop`, `mode_change`):
```json
{
  "min_ts": 300.0,
  "max_ts": 3600.0,
  "step_hint": 300.0,
  "markers": [
    {"ts": 1200.0, "event_type": "scenario_start", "level": null, "part_id": null, "sensor_id": null, "detail": "Scenario arcing"}
  ]
}
```

### `GET /explain?part_id=<id|overall>&ts=<optional>`
Returns deterministic rule-based explanation (and optional validated Gemini rewording when `GEMINI_API_KEY` and `GEMINI_MODEL` are configured) for `part_id` or `"overall"`, at latest state or historical `ts`.
`provenance` is one of: `"RULE-BASED"`, `"AI-WORDED (Gemini)"`, `"RULE-BASED (AI unavailable)"`, `"RULE-BASED (AI output rejected)"`.
```json
{
  "part_id": "winding_hv",
  "status": "CRITICAL",
  "ts": 53400.0,
  "provenance": "RULE-BASED",
  "summary_text": "HV winding hot-spot reached 125.4 degC, exceeding critical limit 120.0 degC.",
  "rule_based_text": "HV winding hot-spot reached 125.4 degC, exceeding critical limit 120.0 degC.",
  "contributing_factors": [...],
  "recommended_actions": [
    {"reason_code": "WINDING_HOTSPOT_TEMP_CRITICAL", "action": "...", "urgency": "HIGH", "source": "TODO-VERIFY: IEC 60076-7"}
  ],
  "data_quality": ["COMPUTED", "SIMULATED"]
}
```

### `POST /mode`
Switch data mode at runtime.
Request:
```json
{"mode": "live", "reason": "Operator switched to live"}
```
Response: `{"mode": "live", "mode_reason": "Operator switched to live"}`

### `POST /scenario`
Trigger a fault scenario (`overheat`, `overload`, `gas_spike`, `arcing`, `pd_burst`, `bushing_degradation`, `reset`).
Request:
```json
{"scenario": "arcing"}
```
Response: `{"scenario": "arcing", "active_scenarios": ["arcing"]}`

---

## WebSocket `/ws`
Sends one JSON message per simulator tick:
```json
{
  "ts": 300.0,
  "mode": "simulation",
  "mode_reason": "Initial mode",
  "asset_id": "tx-33-11-01",
  "active_scenarios": [],
  "replay_mae_degc": null,
  "health": {
    "score": 100.0,
    "factors": [
      {"factor": "thermal", "sub_score": 100.0, "weight": 0.45, "reduction": 0.0},
      {"factor": "dga", "sub_score": 100.0, "weight": 0.35, "reduction": 0.0},
      {"factor": "pd", "sub_score": 100.0, "weight": 0.20, "reduction": 0.0}
    ]
  },
  "parts": {
    "tank": {
      "status": "NORMAL",
      "readings": {
        "top_oil_temp": {
          "value": 51.23,
          "unit": "degC",
          "quality": "COMPUTED",
          "quality_detail": "COMPUTED (from SIMULATED)"
        }
      }
    }
  },
  "alerts_new": [],
  "alerts_active": []
}
```
