# TwinGuard Research Note

## 1. What I Studied
- Thermal loading and insulation ageing behaviour of ONAN power transformers.
- Dissolved Gas Analysis (DGA) fault-type ratio methods and partial discharge (PD) monitoring.
- Industrial HMI/SCADA visualization patterns (digital twin callouts, modelled thermal colormaps, historian timeline playback).

`[WRITE IN MY WORDS: Summarize your motivation and what problem you wanted to explore.]`

## 2. Sources
Sources actually referenced in this repository:
- **IEC 60076-7** — Loading guide for mineral-oil-immersed power transformers (exponential thermal equations, Clause 6.2 relative ageing rate `V = 2^((theta_h - 98)/6)`).
- **IEC 60599 / IEEE C57.104-2019** — Mineral oil-impregnated electrical equipment in service; guide to the interpretation of dissolved and free gases analysis (`CH4/H2`, `C2H2/C2H4`, `C2H4/C2H6` ratio logic).
- **IEC 60270 / IEC 60137** — High-voltage test techniques (partial discharge `pC`) and insulated bushings (`tan delta`).
- **ETDataset** — Zhou et al., *"Informer: Beyond Efficient Transformer for Long Sequence Time-Series Forecasting"* (AAAI 2021), Apache-2.0 License.
- **Open-Meteo API & NESO GB Data Portal** — Public ambient weather and national grid demand data (used as a documented proxy in `live` mode).
- `[ADD SOURCE: Any additional papers, datasheets, or utility manuals you consulted.]`

## 3. What Existing Products Do
`[WRITE IN MY WORDS: Describe how commercial transformer digital twins (e.g., thermal-image digital twin, mixed-reality signal view, history, overload awareness) present asset health and diagnostics.]`

## 4. Gap Found
`[WRITE IN MY WORDS: Explain the gap between opaque ML/black-box alerts or static SCADA tables and an explainable, rule-grounded 3D twin.]`

## 5. Design Decisions & Trade-Offs
- **Config-driven asset registry** (`backend/registry.py`, `backend/assets/transformer.py`): decouples the simulation engine, SQLite historian, and 3D UI from a single transformer.
- **Deterministic rules decide; LLM only rewords** (`backend/rules.py`, `backend/explain.py`, `backend/llm.py`): prevents hallucinated thresholds or unverified actions via strict output validation.
- **Exact GLB + procedural hybrid** (`frontend/public/models/transformer.partmap.json`): preserves exterior GLB geometry while adding procedural internal windings/core for cutaway mode and `tank_bbox_fraction` anchors.

`[WRITE IN MY WORDS: Add any personal trade-offs you chose (e.g., scope, UI density, offline-first design).]`

## 6. Limitations
- Many numerical constants in `docs/verify.md` remain `TODO-VERIFY` placeholders pending datasheet/standard table verification.
- DGA, PD, and auxiliary sensors are synthetic (`SIMULATED`), and `live` load uses a public GB grid-demand proxy rather than physical CT readings.
- Single-asset active view (Switchgear and Generator are placeholders).
