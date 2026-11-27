"""Per-tick digital twin simulator combining data modes, thermal model, health, and rules."""

from __future__ import annotations

import logging
import math
import random
from dataclasses import dataclass
from typing import Any, Literal

from backend import health, rules, thermal
from backend.assets.transformer import TRANSFORMER_ASSET_ID, build_default_registry
from backend.config.transformer_params import DEFAULT_THERMAL_PARAMS, ThermalParams
from backend.fetcher import LiveDataFetcher, LiveFetchError
from backend.registry import AssetConfig, AssetRegistry
from backend.replay import ETDatasetReplay
from backend.scenarios import ScenarioManager

logger = logging.getLogger(__name__)

DataMode = Literal["live", "replay", "simulation"]
QualityTag = Literal["LIVE", "REPLAY", "SIMULATED", "COMPUTED"]


@dataclass
class SimulationConfig:
    seed: int = 42
    real_tick_s: float = 2.0
    sim_minutes_per_tick: float = 5.0
    initial_mode: DataMode = "simulation"


class TransformerSimulator:
    """Asset-agnostic tick runner with transformer physics + simulated diagnostics."""

    def __init__(
        self,
        config: SimulationConfig | None = None,
        registry: AssetRegistry | None = None,
        fetcher: LiveDataFetcher | None = None,
        replay: ETDatasetReplay | None = None,
    ) -> None:
        self.config = config or SimulationConfig()
        self.registry = registry or build_default_registry()
        self.asset: AssetConfig = self.registry.get(TRANSFORMER_ASSET_ID)
        self.fetcher = fetcher or LiveDataFetcher()
        self.replay = replay or ETDatasetReplay()
        self.scenarios = ScenarioManager()
        self.rule_engine = rules.RuleEngine()
        self.rng = random.Random(self.config.seed)

        self.mode: DataMode = self.config.initial_mode
        self.mode_reason: str = "Initial mode"
        self.tick_count: int = 0
        self.sim_time_s: float = 0.0

        self.thermal_params: ThermalParams = DEFAULT_THERMAL_PARAMS
        self.thermal_state = thermal.initial_thermal_state(ambient=28.0, K=0.65, steady_state=True)

        # Baseline simulated internal states
        self._dga_base = {
            "h2": 22.0,
            "ch4": 18.0,
            "c2h2": 0.3,
            "c2h4": 12.0,
            "c2h6": 14.0,
            "co": 140.0,
            "co2": 1100.0,
        }
        self._dga_current = dict(self._dga_base)
        self._buchholz_ml = 2.0
        self._oltc_tap = 0
        self._last_payload: dict[str, Any] | None = None

    def set_mode(self, mode: DataMode, reason: str = "User requested mode switch") -> None:
        if mode not in ("live", "replay", "simulation"):
            raise ValueError(f"Unsupported mode: {mode}")
        self.mode = mode
        self.mode_reason = reason

    def trigger_scenario(self, name: str) -> list[str]:
        return self.scenarios.trigger(name)

    async def _resolve_inputs(self) -> tuple[float, float, QualityTag, float | None]:
        """Return (load_pu, ambient_temp, input_quality, real_oil_temp_if_replay)."""
        if self.mode == "live":
            try:
                sample = await self.fetcher.get_sample()
                return sample.load_pu, sample.ambient_temp, "LIVE", None
            except LiveFetchError as exc:
                logger.warning("Live data fetch failed; auto-switching to replay: %s", exc)
                self.mode = "replay"
                self.mode_reason = f"Live fetch failed ({exc}); auto-switched to replay"

        if self.mode == "replay":
            rs = self.replay.next_sample()
            if rs.from_csv:
                return rs.load_pu, rs.ambient_temp, "REPLAY", rs.real_oil_temp
            if "Live fetch failed" in self.mode_reason:
                if "ETT CSV not found" not in self.mode_reason:
                    self.mode_reason = (
                        f"{self.mode_reason}; ETT CSV not found ({self.replay.csv_path}), using synthetic curve"
                    )
            else:
                self.mode_reason = f"ETT CSV not found ({self.replay.csv_path}); using synthetic curve"
            return rs.load_pu, rs.ambient_temp, "SIMULATED", None

        # simulation mode: synthetic diurnal load & ambient curve
        hour = (self.sim_time_s / 3600.0) % 24.0
        diurnal = math.sin((hour - 6.0) / 24.0 * 2.0 * math.pi)
        ambient = 28.0 + 6.0 * diurnal + self.rng.uniform(-0.3, 0.3)
        load_pu = 0.68 + 0.22 * diurnal + self.rng.uniform(-0.02, 0.02)
        return max(0.2, load_pu), ambient, "SIMULATED", None

    async def step_tick(self, timestamp_s: float | None = None) -> dict[str, Any]:
        """Advance simulation by one tick and return the WebSocket/state payload."""
        dt_sim_s = self.config.sim_minutes_per_tick * 60.0
        dt_min = self.config.sim_minutes_per_tick
        self.tick_count += 1
        self.sim_time_s += dt_sim_s
        ts = timestamp_s if timestamp_s is not None else self.sim_time_s

        mods = self.scenarios.step(dt_min)
        load_pu, ambient, input_quality, real_ot = await self._resolve_inputs()

        if mods.load_override_pu is not None:
            load_pu = mods.load_override_pu
            input_quality = "SIMULATED"

        # Apply overheat cooling degradation via effective ambient/rise scaling
        eff_params = self.thermal_params
        if mods.cooling_efficiency < 1.0:
            eff_params = ThermalParams(
                d_theta_or=self.thermal_params.d_theta_or / mods.cooling_efficiency,
                R=self.thermal_params.R,
                x=self.thermal_params.x,
                y=self.thermal_params.y,
                H=self.thermal_params.H,
                g_r=self.thermal_params.g_r,
                tau_o=self.thermal_params.tau_o,
                tau_w=self.thermal_params.tau_w,
                theta_h_ref=self.thermal_params.theta_h_ref,
                ageing_doubling_k=self.thermal_params.ageing_doubling_k,
                rated_load_mva=self.thermal_params.rated_load_mva,
            )

        self.thermal_state = thermal.step(
            self.thermal_state,
            K=load_pu,
            ambient=ambient,
            dt=dt_sim_s,
            params=eff_params,
        )

        if real_ot is not None:
            self.replay.record_model_oil_temp(self.thermal_state.theta_top_oil, real_ot)

        # Update DGA (slow baseline drift + scenario boost + decay back toward baseline on reset)
        dga_boost = mods.dga_boost or {}
        for gas, base_val in self._dga_base.items():
            target = base_val + dga_boost.get(gas, 0.0) + self.rng.uniform(-0.02 * base_val, 0.03 * base_val)
            curr = self._dga_current[gas]
            rate = 0.45 if target > curr else 0.30
            self._dga_current[gas] = max(0.0, curr + (target - curr) * rate)

        tdcg = sum(self._dga_current[g] for g in ("h2", "ch4", "c2h2", "c2h4", "c2h6", "co"))

        # Partial discharge [pC]
        pd_base = 45.0 + 15.0 * load_pu + self.rng.uniform(-5.0, 12.0)
        if self.rng.random() < 0.05:
            pd_base += self.rng.uniform(10.0, 35.0)
        pd_val = max(0.0, pd_base + mods.pd_boost_pc)

        # Cooling & auxiliaries (all SIMULATED)
        top_oil = self.thermal_state.theta_top_oil
        fan_stage = 0.0 if top_oil < 65.0 else (1.0 if top_oil < 80.0 else 2.0)
        rad_inlet = top_oil - 1.5 + self.rng.uniform(-0.3, 0.3)
        rad_drop = (10.0 + 5.0 * fan_stage) * mods.cooling_efficiency
        rad_outlet = max(ambient + 2.0, rad_inlet - rad_drop)

        core_temp = top_oil + 8.0 * (load_pu ** 1.1) + self.rng.uniform(-0.4, 0.4)
        winding_lv_temp = self.thermal_state.theta_h - 4.5 + self.rng.uniform(-0.4, 0.4)
        ground_current = 0.08 + 0.05 * load_pu + self.rng.uniform(-0.01, 0.02)

        tan_delta_base = 0.32 + 0.02 * load_pu + self.rng.uniform(-0.01, 0.01)
        bushing_hv_1_td = tan_delta_base + mods.tan_delta_boost_pct

        conservator_level = min(98.0, max(20.0, 52.0 + 0.35 * (top_oil - 40.0)))

        if mods.buchholz_rate_ml_per_min > 0.0:
            self._buchholz_ml += mods.buchholz_rate_ml_per_min * dt_min
        else:
            self._buchholz_ml = max(2.0, self._buchholz_ml - 12.0 * dt_min)

        if self.tick_count % 6 == 0:
            self._oltc_tap = max(-8, min(8, round((load_pu - 0.7) * 6.0)))
        oltc_motor = 0.2 + (4.2 if self.tick_count % 6 == 0 else 0.0) + self.rng.uniform(0.0, 0.1)

        # Health score
        h_res = health.compute_health_score(
            theta_h=self.thermal_state.theta_h,
            ageing_rate=self.thermal_state.ageing_rate,
            dga=self._dga_current,
            pd_pc=pd_val,
        )

        # Rule engine evaluation
        scalar_readings = {
            "top_oil_temp": top_oil,
            "hotspot_temp": self.thermal_state.theta_h,
            "ageing_rate": self.thermal_state.ageing_rate,
            "pd_apparent_charge": pd_val,
        }
        alerts = self.rule_engine.evaluate_all(scalar_readings, timestamp_s=ts, dga=self._dga_current)

        computed_from = f"COMPUTED (from {input_quality})"

        raw_values: dict[str, tuple[float, QualityTag, str | None]] = {
            "ambient_temp": (ambient, input_quality, None),
            "load_pu": (load_pu, input_quality, None),
            "ground_current": (ground_current, "SIMULATED", None),
            "top_oil_temp": (top_oil, "COMPUTED", computed_from),
            "core_temp": (core_temp, "SIMULATED", None),
            "hotspot_temp": (self.thermal_state.theta_h, "COMPUTED", computed_from),
            "ageing_rate": (self.thermal_state.ageing_rate, "COMPUTED", computed_from),
            "loss_of_life_hours": (self.thermal_state.loss_of_life_hours, "COMPUTED", computed_from),
            "winding_lv_temp": (winding_lv_temp, "SIMULATED", None),
            "pd_apparent_charge": (pd_val, "SIMULATED", None),
            "bushing_hv_1_tan_delta": (bushing_hv_1_td, "SIMULATED", None),
            "bushing_hv_2_tan_delta": (tan_delta_base, "SIMULATED", None),
            "bushing_hv_3_tan_delta": (tan_delta_base, "SIMULATED", None),
            "bushing_lv_1_tan_delta": (tan_delta_base * 0.9, "SIMULATED", None),
            "bushing_lv_2_tan_delta": (tan_delta_base * 0.9, "SIMULATED", None),
            "bushing_lv_3_tan_delta": (tan_delta_base * 0.9, "SIMULATED", None),
            "radiator_inlet_temp": (rad_inlet, "SIMULATED", None),
            "radiator_outlet_temp": (rad_outlet, "SIMULATED", None),
            "fan_stage": (fan_stage, "SIMULATED", None),
            "conservator_oil_level": (conservator_level, "SIMULATED", None),
            "tdcg": (tdcg, "SIMULATED", None),
            "h2": (self._dga_current["h2"], "SIMULATED", None),
            "ch4": (self._dga_current["ch4"], "SIMULATED", None),
            "c2h2": (self._dga_current["c2h2"], "SIMULATED", None),
            "c2h4": (self._dga_current["c2h4"], "SIMULATED", None),
            "c2h6": (self._dga_current["c2h6"], "SIMULATED", None),
            "co": (self._dga_current["co"], "SIMULATED", None),
            "co2": (self._dga_current["co2"], "SIMULATED", None),
            "buchholz_gas": (self._buchholz_ml, "SIMULATED", None),
            "oltc_tap": (float(self._oltc_tap), "SIMULATED", None),
            "oltc_motor_current": (oltc_motor, "SIMULATED", None),
        }

        parts_payload: dict[str, dict[str, Any]] = {}
        for part in self.asset.parts:
            parts_payload[part.id] = {"status": "NORMAL", "readings": {}}

        for sensor in self.asset.sensors:
            val, qual, qual_note = raw_values[sensor.id]
            entry: dict[str, Any] = {
                "value": round(val, 4),
                "unit": sensor.unit,
                "quality": qual,
            }
            if qual_note is not None:
                entry["quality_detail"] = qual_note
            parts_payload[sensor.part_id]["readings"][sensor.id] = entry

            # Update part status based on sensor thresholds
            if sensor.critical is not None and val >= sensor.critical:
                parts_payload[sensor.part_id]["status"] = "CRITICAL"
            elif (
                sensor.warning is not None
                and val >= sensor.warning
                and parts_payload[sensor.part_id]["status"] != "CRITICAL"
            ):
                parts_payload[sensor.part_id]["status"] = "WARNING"

        alerts_serialized = [
            {
                "part": a.part,
                "sensor": a.sensor,
                "level": a.level,
                "value": round(a.value, 4),
                "threshold": a.threshold,
                "reason_code": a.reason_code,
                "unit": a.unit,
                "count": a.count,
                "first_seen_ts": a.first_seen_ts,
                "last_seen_ts": a.last_seen_ts,
                "details": a.details,
            }
            for a in alerts
        ]
        alerts_new = [a for a in alerts_serialized if a["count"] == 1]

        payload: dict[str, Any] = {
            "ts": ts,
            "mode": self.mode,
            "mode_reason": self.mode_reason,
            "asset_id": self.asset.id,
            "active_scenarios": self.scenarios.active_names(),
            "replay_mae_degc": round(self.replay.get_mae(), 4) if self.replay.get_mae() is not None else None,
            "health": {
                "score": round(h_res.score, 2),
                "factors": [
                    {
                        "factor": c.factor,
                        "sub_score": round(c.sub_score, 2),
                        "weight": c.weight,
                        "reduction": round(c.reduction, 2),
                    }
                    for c in h_res.contributions.values()
                ],
            },
            "parts": parts_payload,
            "alerts_new": alerts_new,
            "alerts_active": alerts_serialized,
        }
        self._last_payload = payload
        return payload
