# TwinGuard
Interactive 3D digital twin for a 33/11 kV ONAN power transformer with deterministic thermal/health rules, historian playback, and rule-based diagnostics.
Live demo: https://twinguard-nqt3.onrender.com | Docs: [Research Note](docs/research-note.md) · [AI Note](docs/ai-note.md)

**Run locally in 3 commands (macOS/Linux):**
1. `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`
2. `.venv/bin/uvicorn backend.main:app --host 127.0.0.1 --port 8000`
3. `cd frontend && npm install && npm run dev`

---

## What It Is
TwinGuard renders an interactive 3D substation transformer where every monitored assembly (tank, windings, bushings, radiator bank, cooling fans, conservator, Buchholz relay, OLTC) is clickable. Selecting a part focuses the camera and displays live/historical telemetry, mini trends, threshold status, and a deterministic `"Why?"` diagnostic breakdown.

- **Screenshots / GIF**: `[ADD OVERVIEW SCREENSHOT]` · `[ADD CUTAWAY / THERMAL VIEW GIF]`
- **Tested versions**: Python `3.15.2` (minimum `3.11+`, pinned in [.python-version](.python-version)), Node.js `24.22.1` (minimum `>=20.0.0`, pinned in [frontend/.nvmrc](frontend/.nvmrc)).

## Quick Start

> No API keys are required. TwinGuard runs out of the box in `simulation` mode with seeded demo history, rule-based explanations, and offline 3D assets. Copying `.env.example` to `.env` is optional.

### macOS / Linux
```bash
# 1. Backend environment
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 2. Start backend (seeds demo history on first boot)
uvicorn backend.main:app --host 127.0.0.1 --port 8000

# 3. In a second terminal: start frontend
cd frontend && npm install && npm run dev
```

### Windows (PowerShell)
```powershell
# 1. Backend environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 2. Start backend
uvicorn backend.main:app --host 127.0.0.1 --port 8000

# 3. In a second terminal: start frontend
cd frontend; npm install; npm run dev
```

### Docker Compose (Alternative)
```bash
docker compose up --build
```
Open `http://localhost:5173`. *(Optional: run `.venv/bin/python scripts/download_ett.py` to enable real ETT CSV replay.)*

## Deployment
TwinGuard deploys as a single Render Docker web service ([Dockerfile](Dockerfile), [render.yaml](render.yaml)) where FastAPI serves both the API/WebSocket and the built `frontend/dist` on the same origin. Free-tier instances can take up to ~1 minute to wake from a cold start, and ephemeral SQLite data resets on redeploy or sleep (with ~75 simulated minutes of demo history re-seeded automatically on boot). See [docs/deploy.md](docs/deploy.md) for step-by-step instructions.

## Data Modes (Real vs Synthetic)
| Mode | Inputs | Quality Badge | Notes |
| --- | --- | --- | --- |
| `simulation` | Synthetic diurnal load & ambient + fault scenarios | `SIMULATED`, `COMPUTED` | Default offline mode |
| `replay` | `data/ETTh1.csv` (`HUFL` load, `OT` oil temp) | `REPLAY`, `COMPUTED` | Reports MAE vs real `OT`. If CSV is missing, falls back to synthetic curve labelled `SIMULATED` |
| `live` | Open-Meteo ambient + NESO GB demand (**PROXY** mapped to `0.4–1.1` p.u.) | `LIVE`, `COMPUTED` | Auto-falls back to `replay` on HTTP/network failure with `mode_reason` |

**Important**: DGA gases (`H2`, `CH4`, `C2H2`, `C2H4`, `C2H6`, `CO`, `CO2`, `TDCG`), partial discharge (`pC`), bushing tan-delta, core/LV winding temperatures, Buchholz gas, and OLTC readings are **SYNTHETIC** and labelled `SIMULATED`.

## Architecture & Asset Registry
```mermaid
flowchart LR
  subgraph Sources
    OM[Open-Meteo + NESO Proxy]
    ETT[ETTh1.csv Replay]
    SIM[Scenario Simulator]
  end
  subgraph Backend["FastAPI Backend"]
    REG[Asset Registry] --> ENG[Thermal + Health + Rules]
    OM & ETT & SIM --> ENG
    ENG --> DB[(SQLite: ticks, readings, alerts, events, audit_log)]
    ENG --> WS[/WebSocket /ws + REST API/]
    ENG --> EXP["Why? Rule Engine + Optional Gemini Validator"]
    ENG --> N8N["Optional n8n Webhook"]
  end
  WS --> UI[React + R3F 3D Twin]
  EXP --> UI
```

Every asset is defined declaratively in [backend/assets/transformer.py](backend/assets/transformer.py) (`parts[]`, `sensors[]`, `scenarios[]`), while [frontend/public/models/transformer.partmap.json](frontend/public/models/transformer.partmap.json) maps part IDs to GLB mesh nodes or procedural `tank_bbox_fraction` anchors ([docs/partmap.md](docs/partmap.md)).

## Thermal Model & Constants
`backend/thermal.py` implements an IEC 60076-7 style ONAN exponential thermal model:
- Steady-state top-oil rise: `d_theta_o = d_theta_or * ((1 + R * K^2) / (1 + R))^x`
- Discrete first-order oil (`tau_o`) and winding (`tau_w`) time constants
- Relative ageing rate (non-thermally-upgraded paper): `V = 2 ** ((theta_h - 98) / 6)`
- Cumulative loss of life: integral of `V` over time (equivalent aged hours)

**Verified** (`theta_h_ref = 98.0 °C`, `ageing_doubling_k = 6.0 K` per IEC 60076-7 Clause 6.2) vs **Assumed / `TODO-VERIFY`** constants (oil/winding exponents, time constants, DGA/PD thresholds, action sources) are catalogued in [docs/verify.md](docs/verify.md).

## "Why?" Explainability Design
All health scores, statuses, and recommended actions come strictly from deterministic rules ([backend/health.py](backend/health.py), [backend/rules.py](backend/rules.py), [backend/explain.py](backend/explain.py)). When `GEMINI_API_KEY` and `GEMINI_MODEL` are configured, [backend/llm.py](backend/llm.py) only rewords the structured rule facts, and a deterministic validator checks every number, sentence count, markdown, and action keyword before displaying `AI-WORDED (Gemini)`—falling back to `RULE-BASED (AI unavailable)` or `RULE-BASED (AI output rejected)` on any failure.

## Limitations & Future Work
- Overload what-if forecasting slider (time-to-limit projection)
- Nameplate-only parameter entry mode (custom `MVA`, `R`, `tau_o`, `g_r`)
- Switchgear and Synchronous Generator assets via the existing config-driven registry
- User-level OIDC/RBAC authentication for read endpoints ([docs/security.md](docs/security.md))
- Real SCADA/MQTT/OPC-UA sensor ingestion and multi-asset substation view

## Testing
```bash
# Backend (macOS/Linux)
.venv/bin/pytest -v

# Backend (Windows PowerShell)
.\.venv\Scripts\python.exe -m pytest -v

# Frontend unit tests & production build
cd frontend && npm test && npm run build
```

## Credits & Licence
- **3D Model**: See [docs/credits.md](docs/credits.md) (CC-BY-4.0 attribution for *"Power Transformer"* by YodhaGameStudio).
- **ETT Dataset**: Zhou et al., *"Informer: Beyond Efficient Transformer for Long Sequence Time-Series Forecasting"* (AAAI 2021), [ETDataset](https://github.com/zhouhaoyi/ETDataset) (Apache-2.0 License).
- **Deployment & Security**: [docs/deploy.md](docs/deploy.md) · [docs/security.md](docs/security.md) · [docs/api.md](docs/api.md).
- **Licence**: MIT (application source code).
