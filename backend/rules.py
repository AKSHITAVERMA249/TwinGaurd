"""Deterministic rule engine: thresholds, hysteresis, alert dedup, and DGA fault hints."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Mapping

from backend.config.transformer_params import (
    DEFAULT_RULES_PARAMS,
    DGALimits,
    RulesParams,
    SensorThreshold,
)

AlertLevel = Literal["NORMAL", "WARNING", "CRITICAL"]


@dataclass
class Alert:
    """Structured alert emitted by deterministic rules."""

    part: str
    sensor: str
    level: Literal["WARNING", "CRITICAL"]
    value: float
    threshold: float
    reason_code: str
    unit: str
    count: int = 1
    first_seen_ts: float = 0.0
    last_seen_ts: float = 0.0
    details: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class DGAFaultHint:
    """IEC 60599 / IEEE C57.104 style DGA fault-type classification."""

    fault_type: str
    ratios: dict[str, float]
    elevated_gases: list[str]
    reason_code: str


def classify_dga_fault(
    dga: Mapping[str, float],
    limits: DGALimits = DEFAULT_RULES_PARAMS.dga_limits,
) -> DGAFaultHint:
    """Classify DGA sample into IEC 60599 fault-type hint."""
    h2 = float(dga.get("h2", 0.0))
    ch4 = float(dga.get("ch4", 0.0))
    c2h2 = float(dga.get("c2h2", 0.0))
    c2h4 = float(dga.get("c2h4", 0.0))
    c2h6 = float(dga.get("c2h6", 0.0))
    co = float(dga.get("co", 0.0))
    co2 = float(dga.get("co2", 0.0))

    normal_checks = {
        "h2": (h2, limits.h2_normal),
        "ch4": (ch4, limits.ch4_normal),
        "c2h2": (c2h2, limits.c2h2_normal),
        "c2h4": (c2h4, limits.c2h4_normal),
        "c2h6": (c2h6, limits.c2h6_normal),
        "co": (co, limits.co_normal),
        "co2": (co2, limits.co2_normal),
    }
    elevated = [gas for gas, (val, lim) in normal_checks.items() if val > lim]

    eps = limits.ratio_eps
    r1 = ch4 / max(h2, eps)      # CH4 / H2
    r2 = c2h2 / max(c2h4, eps)   # C2H2 / C2H4
    r5 = c2h4 / max(c2h6, eps)   # C2H4 / C2H6
    ratios = {"R1_CH4_H2": r1, "R2_C2H2_C2H4": r2, "R5_C2H4_C2H6": r5}

    if not elevated:
        return DGAFaultHint(
            fault_type="NORMAL",
            ratios=ratios,
            elevated_gases=[],
            reason_code="DGA_NORMAL",
        )

    # IEC 60599 ratio classification (boundaries configured in DGALimits as TODO-VERIFY)
    if r2 < limits.r2_low and r1 < limits.r1_pd_max and r5 < limits.r5_low:
        fault = "PD"
    elif r2 > limits.r2_high and r1 >= limits.r1_low and r1 <= limits.r1_high and r5 > limits.r5_mid:
        fault = "D1"
    elif (limits.r2_mid <= r2 <= limits.r2_high or r2 > limits.r2_high) and r5 > limits.r5_mid:
        fault = "D2"
    elif r2 < limits.r2_low and r1 > limits.r1_high and r5 < limits.r5_mid:
        fault = "T1"
    elif r2 < limits.r2_low and r1 > limits.r1_high and (limits.r5_mid <= r5 <= limits.r5_high):
        fault = "T2"
    elif r2 < limits.r2_low and r1 > limits.r1_high and r5 > limits.r5_high:
        fault = "T3"
    else:
        fault = "INDETERMINATE"

    return DGAFaultHint(
        fault_type=fault,
        ratios=ratios,
        elevated_gases=elevated,
        reason_code=f"DGA_FAULT_{fault}",
    )


class RuleEngine:
    """Stateful threshold evaluator with hysteresis and alert deduplication."""

    def __init__(self, params: RulesParams = DEFAULT_RULES_PARAMS) -> None:
        self.params = params
        self._sensor_levels: dict[str, AlertLevel] = {}
        self._active_alerts: dict[tuple[str, str, str], Alert] = {}

    def get_sensor_level(self, sensor: str) -> AlertLevel:
        """Return current hysteresis-tracked level for a sensor."""
        return self._sensor_levels.get(sensor, "NORMAL")

    def _next_level(self, thr: SensorThreshold, value: float, prev: AlertLevel) -> AlertLevel:
        h = thr.hysteresis
        if prev == "NORMAL":
            if value >= thr.critical:
                return "CRITICAL"
            if value >= thr.warning:
                return "WARNING"
            return "NORMAL"

        if prev == "WARNING":
            if value >= thr.critical:
                return "CRITICAL"
            if value < (thr.warning - h):
                return "NORMAL"
            return "WARNING"

        # prev == "CRITICAL"
        if value < (thr.critical - h):
            if value >= (thr.warning - h):
                return "WARNING"
            return "NORMAL"
        return "CRITICAL"

    def _record_alert(
        self,
        part: str,
        sensor: str,
        level: Literal["WARNING", "CRITICAL"],
        value: float,
        threshold: float,
        reason_code: str,
        unit: str,
        timestamp_s: float,
        details: dict[str, Any] | None = None,
    ) -> Alert:
        key = (part, sensor, level)
        existing = self._active_alerts.get(key)
        if existing is not None and (timestamp_s - existing.first_seen_ts) <= self.params.dedup_window_s:
            existing.count += 1
            existing.last_seen_ts = timestamp_s
            existing.value = value
            if details:
                existing.details.update(details)
            return existing

        alert = Alert(
            part=part,
            sensor=sensor,
            level=level,
            value=value,
            threshold=threshold,
            reason_code=reason_code,
            unit=unit,
            count=1,
            first_seen_ts=timestamp_s,
            last_seen_ts=timestamp_s,
            details=dict(details) if details else {},
        )
        self._active_alerts[key] = alert
        return alert

    def evaluate_sensor(
        self,
        sensor: str,
        value: float,
        timestamp_s: float,
        details: dict[str, Any] | None = None,
    ) -> Alert | None:
        """Evaluate a single sensor reading against configured thresholds with hysteresis."""
        thr = self.params.thresholds.get(sensor)
        if thr is None:
            return None

        prev = self.get_sensor_level(sensor)
        curr = self._next_level(thr, value, prev)
        self._sensor_levels[sensor] = curr

        if curr == "NORMAL":
            return None

        threshold_val = thr.critical if curr == "CRITICAL" else thr.warning
        reason_code = f"{thr.part.upper()}_{sensor.upper()}_{curr}"
        return self._record_alert(
            part=thr.part,
            sensor=sensor,
            level=curr,
            value=value,
            threshold=threshold_val,
            reason_code=reason_code,
            unit=thr.unit,
            timestamp_s=timestamp_s,
            details=details,
        )

    def evaluate_dga(
        self,
        dga: Mapping[str, float],
        timestamp_s: float,
    ) -> list[Alert]:
        """Evaluate DGA gas readings and attach IEC 60599 fault-type hint."""
        hint = classify_dga_fault(dga, self.params.dga_limits)
        tdcg = float(
            dga.get(
                "tdcg",
                sum(float(dga.get(g, 0.0)) for g in ("h2", "ch4", "c2h2", "c2h4", "c2h6", "co")),
            )
        )

        dga_inputs = {
            "tdcg": tdcg,
            "h2": float(dga.get("h2", 0.0)),
            "c2h2": float(dga.get("c2h2", 0.0)),
        }
        details = {
            "fault_type": hint.fault_type,
            "fault_reason_code": hint.reason_code,
            "elevated_gases": hint.elevated_gases,
            "ratios": hint.ratios,
        }

        alerts: list[Alert] = []
        for sensor_name, val in dga_inputs.items():
            alert = self.evaluate_sensor(sensor_name, val, timestamp_s, details=details)
            if alert is not None:
                alerts.append(alert)
        return alerts

    def evaluate_all(
        self,
        readings: Mapping[str, float],
        timestamp_s: float,
        dga: Mapping[str, float] | None = None,
    ) -> list[Alert]:
        """Evaluate scalar sensor readings and optional DGA sample."""
        alerts: list[Alert] = []
        for sensor_name, val in readings.items():
            alert = self.evaluate_sensor(sensor_name, float(val), timestamp_s)
            if alert is not None:
                alerts.append(alert)
        if dga is not None:
            alerts.extend(self.evaluate_dga(dga, timestamp_s))
        return alerts
