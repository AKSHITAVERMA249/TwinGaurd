# TwinGuard n8n Alert Workflow

Optional webhook integration for dispatching **CRITICAL** TwinGuard alerts to Telegram (and optionally Email). TwinGuard runs fully without n8n when `N8N_WEBHOOK_URL` is unset.

## Setup
1. Open your n8n instance and import [workflow.json](workflow.json).
2. Configure your **Telegram** credential in n8n and set `TELEGRAM_CHAT_ID` (or replace the expression in the Telegram node).
3. *(Optional)* Enable the **Optional Email Alert** node and attach your SMTP credential.
4. Activate the workflow, copy the Production Webhook URL (e.g. `http://localhost:5678/webhook/twinguard-alert`), and set it in `.env`:
   ```env
   N8N_WEBHOOK_URL=http://localhost:5678/webhook/twinguard-alert
   N8N_NOTIFY_WARNING=false
   ```
5. Test delivery with:
   ```bash
   .venv/bin/python scripts/test_notify.py
   ```
