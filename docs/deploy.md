# TwinGuard Single-Service Deployment (Render Docker)

TwinGuard deploys as a **single Render Docker web service** ([Dockerfile](../Dockerfile), [render.yaml](../render.yaml)):
- Node builds `frontend/dist`.
- FastAPI serves the REST API, WebSocket (`/ws`), and `frontend/dist` on the same origin (`/`).
- No separate frontend host or CORS configuration is needed in production.

> **Ephemeral Disk & Cold Start Note**: On Render's free tier, `DATA_DIR` (`/app/data/twinguard.db`) resets on redeploy or sleep. At startup with an empty DB, TwinGuard automatically seeds ~75 simulated minutes of demo history (including an `arcing` fault and recovery) so the timeline and alert log are never empty. Free-tier instances also sleep after 15 minutes of inactivity and take ~30–60 seconds to wake up.

---

## Step-by-Step Deployment (What You Must Do Manually)
1. **Push to GitHub**: Ensure your latest `main` branch is pushed to GitHub.
2. **Create Render Web Service**:
   - Sign in to [Render](https://render.com).
   - Click **New + -> Blueprint** (or **New + -> Web Service** -> select your GitHub repository -> choose **Docker** runtime).
   - Render detects [render.yaml](../render.yaml) (`healthCheckPath: /health`).
3. **Set Environment Variables in Render Dashboard**:
   - `DEPLOY_MODE`: `public`
   - `TWINGUARD_MODE`: `simulation`
   - `DATA_DIR`: `/app/data`
   - `SCENARIO_AUTO_EXPIRE_S`: `300` (auto-resets injected faults after 5 minutes)
   - `CONTROL_API_KEY`: **set your own secret key manually** in the Render dashboard (never commit it). Reviewers enter this key in the Simulation Controls panel to unlock fault injection.
   - *(Optional)* `GEMINI_API_KEY`, `GEMINI_MODEL`, `N8N_WEBHOOK_URL`
4. **Find the URL & Smoke Test**:
   - Once deployed, copy your Render URL (e.g. `https://twinguard.onrender.com`).
   - Open `https://twinguard.onrender.com/health` and confirm `{"status":"ok", ...}`.
   - Open `https://twinguard.onrender.com/` and verify the 3D transformer loads and streams live ticks within 30 seconds.
5. **Wake Before Sharing & Optional Uptime Pinger**:
   - Open `/health` 1–2 minutes before sharing the link or starting a demo so the free-tier container is warm.
   - *(Optional)* Point a free uptime pinger (e.g. UptimeRobot) at `GET https://<your-app>.onrender.com/health` every 10–14 minutes to reduce cold starts.
