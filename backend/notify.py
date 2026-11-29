"""Optional async n8n webhook notifier for critical TwinGuard alerts (Stage 6C)."""

from __future__ import annotations

import asyncio
from collections import deque
import logging
import os
from typing import Any

import httpx

from backend.explain import build_rule_explanation

logger = logging.getLogger(__name__)


class N8NNotifier:
    """Non-blocking, deduplicated, retrying webhook notifier for n8n."""

    def __init__(
        self,
        webhook_url: str | None = None,
        notify_warning: bool | None = None,
        timeout_s: float = 3.0,
        max_retries: int = 2,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.webhook_url = (
            webhook_url
            if webhook_url is not None
            else os.getenv("N8N_WEBHOOK_URL", "").strip()
        )
        if notify_warning is not None:
            self.notify_warning = notify_warning
        else:
            self.notify_warning = os.getenv("N8N_NOTIFY_WARNING", "").lower() in ("1", "true", "yes")
        self.timeout_s = timeout_s
        self.max_retries = max_retries
        self._client = client
        self._sent_keys: deque[tuple[str, str, str, float]] = deque(maxlen=1000)

    @property
    def enabled(self) -> bool:
        return bool(self.webhook_url)

    def _should_notify(self, alert: dict[str, Any]) -> bool:
        level = str(alert.get("level", "")).upper()
        if level == "CRITICAL":
            return True
        if level == "WARNING" and self.notify_warning:
            return True
        return False

    async def _post_with_retry(self, body: dict[str, Any]) -> bool:
        owns_client = self._client is None
        client = self._client or httpx.AsyncClient()
        try:
            for attempt in range(self.max_retries + 1):
                try:
                    resp = await client.post(
                        self.webhook_url,
                        json=body,
                        timeout=self.timeout_s,
                    )
                    if resp.status_code < 400:
                        return True
                    logger.warning(
                        "n8n webhook returned HTTP %s (attempt %d)",
                        resp.status_code,
                        attempt + 1,
                    )
                except Exception as exc:
                    logger.warning(
                        "n8n webhook failed (%s, attempt %d)",
                        type(exc).__name__,
                        attempt + 1,
                    )
                if attempt < self.max_retries:
                    await asyncio.sleep(0.2 * (attempt + 1))
            return False
        finally:
            if owns_client:
                await client.aclose()

    async def notify_tick(self, payload: dict[str, Any]) -> int:
        """Send webhook notifications for eligible new alerts in payload. Returns sent count."""
        if not self.enabled:
            return 0

        alerts_new = payload.get("alerts_new", [])
        if not alerts_new:
            return 0

        sent = 0
        for alert in alerts_new:
            if not self._should_notify(alert):
                continue
            key = (
                str(alert["part"]),
                str(alert["sensor"]),
                str(alert["level"]),
                float(alert["first_seen_ts"]),
            )
            if key in self._sent_keys:
                continue
            self._sent_keys.append(key)

            try:
                exp = build_rule_explanation("overall", payload)
                summary = exp["rule_based_text"]
            except Exception:
                summary = f"{alert['level']} on {alert['part']}.{alert['sensor']}"

            body = {
                "asset_id": payload.get("asset_id"),
                "part_id": alert.get("part"),
                "sensor_id": alert.get("sensor"),
                "level": alert.get("level"),
                "value": alert.get("value"),
                "unit": alert.get("unit"),
                "threshold": alert.get("threshold"),
                "reason": alert.get("reason_code"),
                "summary": summary,
                "ts": payload.get("ts"),
                "mode": payload.get("mode"),
                "quality": exp.get("data_quality", []) if "exp" in locals() else [],
            }
            if await self._post_with_retry(body):
                sent += 1
        return sent
