# TwinGuard Security & Threat Model

## 1. Assets Protected
- **Control plane (`POST /mode`, `POST /scenario`)**: Can switch data sources or inject simulated fault scenarios.
- **Telemetry & historian database (`data/twinguard.db`)**: Stores readings, snapshots, alerts, events, and audit logs.
- **External API keys (`.env`)**: `GEMINI_API_KEY` (LLM wording) and `N8N_WEBHOOK_URL` (alert webhook).
- **Server availability**: FastAPI HTTP workers, SQLite I/O, and WebSocket broadcast loop.

## 2. Who Could Abuse What & Implemented Mitigations

| Threat | Implemented Mitigation |
| --- | --- |
| Unauthorized mode/fault injection on `POST /mode` or `POST /scenario` | `X-API-Key` header checked with constant-time `secrets.compare_digest` against `CONTROL_API_KEY`. When `CONTROL_API_KEY` is unset and `DEPLOY_MODE=public`, control endpoints return `403`. |
| Unbounded API or WebSocket flooding (DoS) | Sliding 60-second per-IP `RateLimiter` (`RATE_LIMIT_PER_MIN`, `429` on excess) on all HTTP routes; `MAX_WS_CONNECTIONS` cap (`1008` close on excess) on `/ws`. |
| Oversized historian queries stalling SQLite | `/history` and `/timeline` enforce `step` in `1..2000`, `to >= from`, and max span of `30 days` (`2,592,000` s). |
| Malformed IDs or injection in query/body inputs | Strict Pydantic validation on `ModeRequest`, `ScenarioRequest`, and `^[a-zA-Z0-9_-]+$` regex + length bounds on `sensor`, `part_id`, and `asset_id`. |
| Cross-origin data theft or clickjacking | `ALLOWED_ORIGINS` CORS allowlist (`*` stripped in `DEPLOY_MODE=public`, `allow_credentials=False`) + `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store`. |
| Stack trace / internal path leakage on errors | Global exception handler returns `500 {"detail": "Internal server error"}` while logging details server-side only. |
| Untracked control-plane tampering | Every `POST /mode` and `POST /scenario` attempt (`allowed` / `rejected_*`) is recorded in SQLite `audit_log` with SHA-256 hashed client IP (`client_ip_hash`), never storing raw IPs or keys. |
| Key leakage in frontend build or storage | `?dev=1` Simulation Controls keep `X-API-Key` in React/Zustand memory only (never `localStorage`, `sessionStorage`, or Vite env). |

## 3. Known Gaps
- **In-memory rate limiter**: Per-process only; resets on restart and does not share state across multiple workers.
- **No user-level authentication/RBAC**: Read endpoints (`GET *`, `/ws`) are intentionally unauthenticated; control uses a single shared `CONTROL_API_KEY`.
- **No TLS termination in app**: `uvicorn` serves plain HTTP/WS locally; TLS must be terminated by a reverse proxy in production.
- **Trusted proxy headers**: Rate limiting and `audit_log` use `request.client.host` directly without parsing `X-Forwarded-For`.

## 4. Production Recommendations
1. Place TwinGuard behind a TLS-terminating reverse proxy (Nginx, Caddy, or cloud ALB) enforcing HTTPS/WSS.
2. Set `DEPLOY_MODE=public`, a strong random `CONTROL_API_KEY`, and an explicit `ALLOWED_ORIGINS` domain.
3. Add authentication (OIDC/SSO or mTLS) in front of read endpoints if telemetry is confidential.
4. Run behind a single worker or move rate limiting to Redis/reverse-proxy if scaling horizontally.
