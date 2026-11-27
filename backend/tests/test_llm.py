"""Unit tests for Gemini rewording, validation, fallback, and caching (Stage 6B)."""

from __future__ import annotations

import asyncio
from pathlib import Path
import time

from backend.llm import GeminiReworder


def _sample_explanation() -> dict:
    return {
        "part_id": "bushing_hv_1",
        "status": "CRITICAL",
        "ts": 1200.0,
        "provenance": "RULE-BASED",
        "rule_based_text": "HV bushing partial discharge reached 1450.0 pC, exceeding critical limit 1000.0 pC.",
        "summary_text": "HV bushing partial discharge reached 1450.0 pC, exceeding critical limit 1000.0 pC.",
        "contributing_factors": [
            {
                "type": "alert",
                "part": "bushing_hv_1",
                "sensor": "pd_apparent_charge",
                "level": "CRITICAL",
                "value": 1450.0,
                "unit": "pC",
                "threshold": 1000.0,
                "reason_code": "BUSHING_HV_PD_APPARENT_CHARGE_CRITICAL",
            }
        ],
        "recommended_actions": [
            {
                "reason_code": "BUSHING_HV_PD_APPARENT_CHARGE_CRITICAL",
                "action": "Inspect HV bushing insulation immediately; high PD risks flashover.",
                "urgency": "CRITICAL",
                "source": "TODO-VERIFY: IEC 60270 / IEC 60137",
            }
        ],
        "data_quality": ["SIMULATED"],
    }


def test_valid_gemini_reply_accepted_and_cached(tmp_path: Path) -> None:
    calls = {"n": 0}

    def fake_client(model: str, sys_p: str, user_j: str) -> str:
        calls["n"] += 1
        return "HV bushing partial discharge is at 1450.0 pC above the 1000.0 pC critical limit. Inspect HV bushing insulation immediately."

    reworder = GeminiReworder(
        api_key="test-key",
        model="test-model",
        min_interval_s=0.0,
        rejection_log_path=tmp_path / "rej.jsonl",
        client_fn=fake_client,
    )
    exp = _sample_explanation()
    r1 = asyncio.run(reworder.reword(exp))
    assert r1["provenance"] == "AI-WORDED (Gemini)"
    assert "1450.0 pC" in r1["summary_text"]
    assert calls["n"] == 1

    # Cache hit avoids second call
    r2 = asyncio.run(reworder.reword(exp))
    assert r2["provenance"] == "AI-WORDED (Gemini)"
    assert calls["n"] == 1


def test_invented_number_rejected_and_logged(tmp_path: Path) -> None:
    log_file = tmp_path / "rej.jsonl"

    def bad_client(model: str, sys_p: str, user_j: str) -> str:
        return "HV bushing PD is 1450.0 pC and temperature reached 999.0 C."

    reworder = GeminiReworder(
        api_key="test-key",
        model="test-model",
        min_interval_s=0.0,
        rejection_log_path=log_file,
        client_fn=bad_client,
    )
    exp = _sample_explanation()
    res = asyncio.run(reworder.reword(exp))
    assert res["provenance"] == "RULE-BASED (AI output rejected)"
    assert res["summary_text"] == exp["rule_based_text"]
    assert log_file.exists()
    assert "invented_number:999.0" in log_file.read_text(encoding="utf-8")


def test_timeout_and_missing_key_fallback(tmp_path: Path) -> None:
    exp = _sample_explanation()

    # Missing key
    no_key = GeminiReworder(api_key="", model="", rejection_log_path=tmp_path / "r1.jsonl")
    res_nk = asyncio.run(no_key.reword(exp))
    assert res_nk["provenance"] == "RULE-BASED (AI unavailable)"
    assert res_nk["summary_text"] == exp["rule_based_text"]

    # Timeout
    def slow_client(model: str, sys_p: str, user_j: str) -> str:
        time.sleep(0.3)
        return "Too late."

    slow = GeminiReworder(
        api_key="k",
        model="m",
        timeout_s=0.05,
        min_interval_s=0.0,
        rejection_log_path=tmp_path / "r2.jsonl",
        client_fn=slow_client,
    )
    res_to = asyncio.run(slow.reword(exp))
    assert res_to["provenance"] == "RULE-BASED (AI unavailable)"
    assert res_to["summary_text"] == exp["rule_based_text"]
