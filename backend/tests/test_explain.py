"""Unit tests for rule-based explanation engine (Stage 6A)."""

from __future__ import annotations

import asyncio
import re
from fastapi.testclient import TestClient

from backend.config.transformer_params import default_sensor_thresholds
from backend.explain import EXPLANATION_TEMPLATES, RECOMMENDED_ACTIONS, build_rule_explanation
from backend.main import create_app
from backend.simulator import SimulationConfig, TransformerSimulator


def test_every_rules_reason_code_has_template_and_action() -> None:
    for sensor, thr in default_sensor_thresholds().items():
        for level in ("WARNING", "CRITICAL"):
            code = f"{thr.part.upper()}_{sensor.upper()}_{level}"
            assert code in EXPLANATION_TEMPLATES, f"Missing template for {code}"
            assert code in RECOMMENDED_ACTIONS, f"Missing action for {code}"

    for fault in ("NORMAL", "PD", "D1", "D2", "T1", "T2", "T3", "INDETERMINATE"):
        code = "DGA_NORMAL" if fault == "NORMAL" else f"DGA_FAULT_{fault}"
        assert code in EXPLANATION_TEMPLATES
        assert code in RECOMMENDED_ACTIONS


def test_arcing_explanation_names_c2h2_and_pd_without_invented_numbers() -> None:
    async def run() -> dict:
        sim = TransformerSimulator(config=SimulationConfig(seed=42, initial_mode="simulation"))
        sim.trigger_scenario("arcing")
        payload = {}
        for _ in range(5):
            payload = await sim.step_tick()
        return payload

    state = asyncio.run(run())
    exp_bushing = build_rule_explanation("bushing_hv_1", state)
    assert exp_bushing["status"] == "CRITICAL"
    assert exp_bushing["provenance"] == "RULE-BASED"
    assert "partial discharge" in exp_bushing["summary_text"].lower()

    exp_cons = build_rule_explanation("conservator", state)
    assert "c2h2" in exp_cons["summary_text"].lower() or "acetylene" in exp_cons["summary_text"].lower()

    # Check that no number in summary_text is invented (every number appears in input facts)
    allowed_nums = set()
    for f in exp_bushing["contributing_factors"]:
        for k in ("value", "threshold"):
            if f.get(k) is not None:
                allowed_nums.add(str(f[k]))
    for num in re.findall(r"\d+(?:\.\d+)?", exp_bushing["summary_text"]):
        assert num in allowed_nums, f"Unexpected number {num} in {exp_bushing['summary_text']}"


def test_explain_endpoint_live_and_historical(tmp_path) -> None:
    app = create_app(db_path=str(tmp_path / "exp.db"), tick_interval_s=5.0, initial_mode="simulation")
    with TestClient(app) as client:
        r_overall = client.get("/explain", params={"part_id": "overall"})
        assert r_overall.status_code == 200
        assert r_overall.json()["provenance"].startswith("RULE-BASED")

        ts = r_overall.json()["ts"]
        r_hist = client.get("/explain", params={"part_id": "tank", "ts": ts})
        assert r_hist.status_code == 200
        assert r_hist.json()["part_id"] == "tank"

        r_bad = client.get("/explain", params={"part_id": "nonexistent"})
        assert r_bad.status_code == 404
