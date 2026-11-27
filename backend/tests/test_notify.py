"""Unit tests for n8n webhook notifier (Stage 6C)."""

from __future__ import annotations

import asyncio
import httpx

from backend.notify import N8NNotifier


def _sample_payload(level: str = "CRITICAL") -> dict:
    return {
        "ts": 1200.0,
        "mode": "simulation",
        "asset_id": "tx-33-11-01",
        "health": {"score": 67.6, "factors": []},
        "parts": {},
        "alerts_new": [
            {
                "part": "bushing_hv",
                "sensor": "pd_apparent_charge",
                "level": level,
                "value": 1450.0,
                "threshold": 1000.0,
                "reason_code": f"BUSHING_HV_PD_APPARENT_CHARGE_{level}",
                "unit": "pC",
                "count": 1,
                "first_seen_ts": 1200.0,
                "last_seen_ts": 1200.0,
            }
        ],
        "alerts_active": [],
    }


def test_notifier_disabled_when_unset() -> None:
    n = N8NNotifier(webhook_url="")
    assert not n.enabled
    assert asyncio.run(n.notify_tick(_sample_payload())) == 0


def test_notifier_sends_once_per_alert_and_retries() -> None:
    attempts = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        if attempts["count"] == 1:
            return httpx.Response(503, text="temporary error")
        return httpx.Response(200, json={"ok": True})

    async def run() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            n = N8NNotifier(webhook_url="http://n8n.local/webhook/tg", max_retries=2, client=client)
            payload = _sample_payload("CRITICAL")
            sent1 = await n.notify_tick(payload)
            assert sent1 == 1
            assert attempts["count"] == 2  # 1st failed (503), 2nd succeeded

            # Same alert again -> deduplicated, not re-sent
            sent2 = await n.notify_tick(payload)
            assert sent2 == 0
            assert attempts["count"] == 2

    asyncio.run(run())


def test_notifier_survives_total_failure() -> None:
    def failing(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    async def run() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(failing)) as client:
            n = N8NNotifier(webhook_url="http://n8n.local/webhook/tg", max_retries=1, client=client)
            sent = await n.notify_tick(_sample_payload("CRITICAL"))
            assert sent == 0

    asyncio.run(run())
