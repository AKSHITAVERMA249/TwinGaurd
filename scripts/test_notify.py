"""Send a sample critical alert payload to N8N_WEBHOOK_URL (or print if unset)."""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

from backend.notify import N8NNotifier

load_dotenv()


async def main() -> None:
    url = os.getenv("N8N_WEBHOOK_URL", "").strip()
    sample = {
        "ts": 1200.0,
        "mode": "simulation",
        "asset_id": "tx-33-11-01",
        "health": {"score": 67.6, "factors": []},
        "parts": {},
        "alerts_new": [
            {
                "part": "bushing_hv",
                "sensor": "pd_apparent_charge",
                "level": "CRITICAL",
                "value": 1450.0,
                "threshold": 1000.0,
                "reason_code": "BUSHING_HV_PD_APPARENT_CHARGE_CRITICAL",
                "unit": "pC",
                "count": 1,
                "first_seen_ts": 1200.0,
                "last_seen_ts": 1200.0,
            }
        ],
        "alerts_active": [],
    }
    if not url:
        print("N8N_WEBHOOK_URL is not set. Sample payload:")
        print(json.dumps(sample, indent=2))
        return

    notifier = N8NNotifier(webhook_url=url)
    sent = await notifier.notify_tick(sample)
    print(f"Sent {sent} notification(s) to {url}")


if __name__ == "__main__":
    asyncio.run(main())
