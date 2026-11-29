"""Fault-injection scenario manager with smooth ramp-in and ramp-out."""

from __future__ import annotations

from dataclasses import dataclass
import time

VALID_SCENARIOS = {
    "overheat",
    "overload",
    "gas_spike",
    "arcing",
    "pd_burst",
    "bushing_degradation",
    "reset",
}


@dataclass
class ScenarioModifiers:
    """Aggregated physical modifiers applied to the simulator per tick."""

    cooling_efficiency: float = 1.0
    load_override_pu: float | None = None
    dga_boost: dict[str, float] | None = None
    pd_boost_pc: float = 0.0
    tan_delta_boost_pct: float = 0.0
    buchholz_rate_ml_per_min: float = 0.0


class ScenarioManager:
    """Manages active fault scenarios with smooth ramping in and out."""

    def __init__(
        self,
        ramp_in_per_min: float = 0.35,
        ramp_out_per_min: float = 0.25,
        auto_expire_s: float | None = None,
    ) -> None:
        self.ramp_in_per_min = ramp_in_per_min
        self.ramp_out_per_min = ramp_out_per_min
        self.auto_expire_s = auto_expire_s
        self._targets: dict[str, float] = {}
        self._intensities: dict[str, float] = {}
        self._activated_at: dict[str, float] = {}

    def trigger(self, name: str) -> list[str]:
        """Activate a scenario or reset all active scenarios."""
        if name not in VALID_SCENARIOS:
            raise ValueError(f"Unknown scenario '{name}'. Valid: {sorted(VALID_SCENARIOS)}")

        if name == "reset":
            for k in list(self._targets.keys()):
                self._targets[k] = 0.0
            self._activated_at.clear()
            return self.active_names()

        self._targets[name] = 1.0
        self._intensities.setdefault(name, 0.0)
        self._activated_at[name] = time.monotonic()
        return self.active_names()

    def active_names(self) -> list[str]:
        return sorted(k for k, v in self._targets.items() if v > 0.0 or self._intensities.get(k, 0.0) > 0.01)

    def step(self, dt_minutes: float) -> ScenarioModifiers:
        """Advance scenario intensities by dt_minutes and return combined modifiers."""
        if self.auto_expire_s is not None:
            now = time.monotonic()
            for name, started in list(self._activated_at.items()):
                if (now - started) >= self.auto_expire_s:
                    self._targets[name] = 0.0
                    self._activated_at.pop(name, None)
        for name in list(set(self._targets.keys()) | set(self._intensities.keys())):
            target = self._targets.get(name, 0.0)
            curr = self._intensities.get(name, 0.0)
            if curr < target:
                curr = min(target, curr + self.ramp_in_per_min * dt_minutes)
            elif curr > target:
                curr = max(target, curr - self.ramp_out_per_min * dt_minutes)
            if curr <= 1e-4 and target == 0.0:
                self._intensities.pop(name, None)
                self._targets.pop(name, None)
            else:
                self._intensities[name] = curr

        ov = self._intensities.get("overheat", 0.0)
        ol = self._intensities.get("overload", 0.0)
        gs = self._intensities.get("gas_spike", 0.0)
        arc = self._intensities.get("arcing", 0.0)
        pd = self._intensities.get("pd_burst", 0.0)
        bd = self._intensities.get("bushing_degradation", 0.0)

        cooling_eff = max(0.35, 1.0 - 0.60 * ov)
        load_override = 0.9 + 0.45 * ol if ol > 0.0 else None

        dga_boost = {
            "h2": 260.0 * gs + 620.0 * arc,
            "ch4": 340.0 * gs + 140.0 * arc,
            "c2h2": 2.0 * gs + 95.0 * arc,
            "c2h4": 420.0 * gs + 110.0 * arc,
            "c2h6": 120.0 * gs + 25.0 * arc,
            "co": 220.0 * gs + 150.0 * arc,
            "co2": 800.0 * gs + 400.0 * arc,
        }

        pd_boost = 1400.0 * arc + 950.0 * pd + 420.0 * bd
        tan_delta_boost = 0.85 * bd + 0.25 * arc
        buchholz_rate = 18.0 * arc + 8.0 * gs

        return ScenarioModifiers(
            cooling_efficiency=cooling_eff,
            load_override_pu=load_override,
            dga_boost=dga_boost,
            pd_boost_pc=pd_boost,
            tan_delta_boost_pct=tan_delta_boost,
            buchholz_rate_ml_per_min=buchholz_rate,
        )
