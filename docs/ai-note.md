# TwinGuard AI Collaboration Note

## 1. Which Parts AI Produced
- Backend physics, health scoring, rule engine, FastAPI/WebSocket server, SQLite historian, and unit tests (`backend/`).
- React + TypeScript + React Three Fiber 3D scene, thermal shader, HMI panels, timeline scrubber, and Vitest tests (`frontend/`).
- Documentation, deployment configs, and validation scripts (`docs/`, `scripts/`, `n8n/`).

## 2. How I Checked Them
- **Automated unit & integration tests**: 44 backend tests (`pytest`) covering hand-calculated thermal ageing (`V(98)=1.0`, `V(110)=4.0`, `V(86)=0.25`), `tau_o` 63.2% step response, health monotonicity, rule hysteresis/dedup, snapshot/timeline persistence, LLM validator rejections, n8n retries, and security controls; plus 3 frontend Vitest tests and `tsc -b && vite build`.
- **Standard-verification ledger (`docs/verify.md`)**: Every unverified constant, threshold, and action source was explicitly flagged `TODO-VERIFY` instead of being treated as authoritative.
- **Part-map & GLB validator (`scripts/validate_partmap.py`)**: Parsed the GLB binary JSON chunk directly to verify zero stray meshes and 100% ID alignment with the backend registry.
- **Browser verification**: Inspected live 3D rendering, cutaway mode, `arcing`/`overheat` fault states, thermal view, timeline scrubbing, and `Why?` popovers with zero console errors.
- **LLM output rejection log**: `backend/llm.py` logs any rejected Gemini rewording (invented numbers, markdown, >3 sentences, unapproved action verbs) to `logs/explain_rejections.jsonl`.
- `[MY EXAMPLE: Describe any manual calculation, datasheet check, or browser test you performed yourself.]`

## 3. One Place I Overruled the AI
- **GLB bushing & duplicate geometry handling**: Inspection of the uploaded GLB revealed 3 orphaned duplicate source meshes (`54,024` -> `27,012` triangles) and a 2+3+1 bushing layout rather than 3+3; the AI stopped without guessing, and I directed the exact mapping (`bushing_hv_1..2`, procedural clone `bushing_hv_3`, decorative `bushing_lv_neutral`).
- `[MY EXAMPLE: Add another concrete place where you overruled or corrected the AI (e.g., UI layout, security boundary, or constant choice).]`
