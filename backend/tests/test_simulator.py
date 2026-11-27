"""Unit tests for simulator determinism, scenarios, and live->replay fallback."""

from __future__ import annotations

import asyncio
import httpx

from pathlib import Path

from backend.fetcher import LiveDataFetcher
from backend.replay import ETDatasetReplay
from backend.simulator import SimulationConfig, TransformerSimulator


def test_simulator_deterministic_with_fixed_seed() -> None:
    async def run_sim(seed: int) -> list[dict]:
        sim = TransformerSimulator(config=SimulationConfig(seed=seed, initial_mode="simulation"))
        return [await sim.step_tick() for _ in range(5)]

    out1 = asyncio.run(run_sim(123))
    out2 = asyncio.run(run_sim(123))
    assert out1 == out2


def test_arcing_scenario_raises_c2h2_and_pd_then_decays_on_reset() -> None:
    async def run() -> None:
        sim = TransformerSimulator(config=SimulationConfig(seed=42, initial_mode="simulation"))
        base = await sim.step_tick()
        base_c2h2 = base["parts"]["conservator"]["readings"]["c2h2"]["value"]
        base_pd = base["parts"]["bushing_hv_1"]["readings"]["pd_apparent_charge"]["value"]

        sim.trigger_scenario("arcing")
        for _ in range(4):
            fault = await sim.step_tick()

        fault_c2h2 = fault["parts"]["conservator"]["readings"]["c2h2"]["value"]
        fault_pd = fault["parts"]["bushing_hv_1"]["readings"]["pd_apparent_charge"]["value"]
        assert fault_c2h2 > base_c2h2 + 20.0
        assert fault_pd > base_pd + 500.0

        sim.trigger_scenario("reset")
        for _ in range(10):
            decayed = await sim.step_tick()

        decayed_c2h2 = decayed["parts"]["conservator"]["readings"]["c2h2"]["value"]
        decayed_pd = decayed["parts"]["bushing_hv_1"]["readings"]["pd_apparent_charge"]["value"]
        assert decayed_c2h2 < fault_c2h2
        assert decayed_pd < fault_pd

    asyncio.run(run())


def test_live_failure_auto_switches_to_replay_with_reason(tmp_path: Path) -> None:
    csv_file = tmp_path / "ETTh1.csv"
    csv_file.write_text(
        "date,HUFL,HULL,MUFL,MULL,LUFL,LULL,OT\n"
        "2016-07-01 00:00:00,12.0,2.0,5.0,1.0,2.0,1.0,31.0\n",
        encoding="utf-8",
    )

    def failing_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"error": "upstream unavailable"})

    async def run() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(failing_handler)) as client:
            fetcher = LiveDataFetcher(client=client)
            sim = TransformerSimulator(
                config=SimulationConfig(seed=7, initial_mode="live"),
                fetcher=fetcher,
                replay=ETDatasetReplay(csv_path=csv_file),
            )
            payload = await sim.step_tick()
            assert sim.mode == "replay"
            assert payload["mode"] == "replay"
            assert "Live fetch failed" in payload["mode_reason"]
            assert payload["parts"]["site"]["readings"]["load_pu"]["quality"] == "REPLAY"

    asyncio.run(run())


def test_replay_without_csv_labels_simulated_and_sets_reason(tmp_path: Path) -> None:
    async def run() -> None:
        sim = TransformerSimulator(
            config=SimulationConfig(seed=7, initial_mode="replay"),
            replay=ETDatasetReplay(csv_path=tmp_path / "missing_ETTh1.csv"),
        )
        payload = await sim.step_tick()
        assert payload["mode"] == "replay"
        assert "ETT CSV not found" in payload["mode_reason"]
        assert "synthetic curve" in payload["mode_reason"]
        assert payload["parts"]["site"]["readings"]["load_pu"]["quality"] == "SIMULATED"
        assert payload["replay_mae_degc"] is None

    asyncio.run(run())
