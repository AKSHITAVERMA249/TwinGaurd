# TwinGuard 2–3 Minute Demo Script

1. **Opening & Live Data (`0:00 – 0:25`)**:
   - Show the `TwinGuard` desktop view in `LIVE STREAM` (`simulation` or `live` mode), pointing out the 3D substation transformer, callout tags with data-quality badges, and overall `HEALTH` score.
2. **Select a Bushing (`0:25 – 0:45`)**:
   - Click `HV Bushing Phase A` in the 3D scene (or left hierarchy tree). Point out the smooth camera focus, `Part Telemetry` readings (`Partial Discharge`, `Tan Delta`), threshold markers, and mini trend sparkline.
3. **Inject Fault (`arcing`) & Watch Visuals (`0:45 – 1:15`)**:
   - Click `arcing` in Simulation Controls. Show `HV Bushing Phase A` and `Conservator` turning red and pulsing (`CRITICAL`), `Active Alerts` populating, and `HEALTH` dropping.
4. **"Why?" Panel (`1:15 – 1:40`)**:
   - Point to the `WHY?` box (and click `Why?` next to `HEALTH` in the top bar). Highlight the provenance badge (`RULE-BASED` or `AI-WORDED (Gemini)`), factor score reductions, and `TODO-VERIFY` action sources.
5. **Phone / Telegram Alert (`1:40 – 1:55`)** *(if n8n is configured)*:
   - Show the Telegram notification triggered by the `CRITICAL` alert via `n8n/workflow.json`.
6. **Thermal View & Cutaway (`1:55 – 2:20`)**:
   - Click `reset`, trigger `overheat`, toggle `Thermal view: ON` (pointing out the `MODELLED THERMAL VIEW` legend), and toggle `Cutaway: ON` to reveal the 3-phase core and concentric HV/LV windings.
7. **Timeline Rewind & Back to LIVE (`2:20 – 2:45`)**:
   - Scrub the bottom historian timeline back to the `arcing` marker (`HISTORICAL PLAYBACK` banner, 3D + readings rewind), then click `LIVE` to snap back to the live stream.
8. **Architecture One-Liner (`2:45 – 3:00`)**:
   - *"TwinGuard is config-driven from a single asset registry, keeps all decisions deterministic in Python rules, and uses 3D + optional LLM wording strictly for operator clarity."*
