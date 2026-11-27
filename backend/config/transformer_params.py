"""Configuration parameters and standard-referenced constants for a 33/11 kV ONAN power transformer.

Every constant includes a comment citing the governing standard. Unverified
constants are marked TODO-VERIFY and catalogued in docs/verify.md.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class ThermalParams:
    """IEC 60076-7 thermal model constants for an ONAN power transformer."""

    # Top-oil temperature rise at rated losses [K]
    # TODO-VERIFY: IEC 60076-7:2018 Table 5 (ONAN power transformer)
    d_theta_or: float = 55.0

    # Ratio of load losses at rated current to no-load losses (P_k / P_0) [dimensionless]
    # TODO-VERIFY: IEC 60076-7:2018 Table 5 (ONAN power transformer)
    R: float = 6.0

    # Oil exponent for ONAN cooling [dimensionless]
    # TODO-VERIFY: IEC 60076-7:2018 Table 5 (ONAN power transformer)
    x: float = 0.8

    # Winding exponent for ONAN cooling [dimensionless]
    # TODO-VERIFY: IEC 60076-7:2018 Table 5 (ONAN power transformer)
    y: float = 1.3

    # Hot-spot factor [dimensionless]
    # TODO-VERIFY: IEC 60076-7:2018 Table 5 (ONAN power transformer)
    H: float = 1.3

    # Average winding-to-oil temperature gradient at rated current [K]
    # TODO-VERIFY: IEC 60076-7:2018 / transformer heat-run test report
    g_r: float = 17.0

    # Oil time constant [s] (placeholder 210 min = 12600 s)
    # TODO-VERIFY: IEC 60076-7:2018 Table 5 (ONAN power transformer)
    tau_o: float = 12600.0

    # Winding time constant [s] (placeholder 10 min = 600 s)
    # TODO-VERIFY: IEC 60076-7:2018 Table 5 (ONAN power transformer)
    tau_w: float = 600.0

    # Reference hot-spot temperature where relative ageing rate V = 1.0 [degC]
    # VERIFIED: IEC 60076-7 Clause 6.2 (non-thermally-upgraded paper)
    theta_h_ref: float = 98.0

    # Doubling interval for relative ageing rate V [K]
    # VERIFIED: IEC 60076-7 Clause 6.2 (non-thermally-upgraded paper)
    ageing_doubling_k: float = 6.0

    # Nameplate rated apparent power for 33/11 kV ONAN unit [MVA]
    # TODO-VERIFY: Asset nameplate specification
    rated_load_mva: float = 20.0


@dataclass(frozen=True)
class HealthWeights:
    """Weights for fused asset health score (must sum to 1.0)."""

    # TODO-VERIFY: CIGRE TB 761 / utility asset health index weighting
    thermal: float = 0.45

    # TODO-VERIFY: CIGRE TB 761 / utility asset health index weighting
    dga: float = 0.35

    # TODO-VERIFY: CIGRE TB 761 / utility asset health index weighting
    pd: float = 0.20


@dataclass(frozen=True)
class HealthScaleParams:
    """Breakpoints for deterministic sub-score mapping (0-100)."""

    # Hot-spot temperature breakpoints [degC]
    # TODO-VERIFY: IEC 60076-7:2018 Table 1 & Table 2 (normal / emergency loading)
    hotspot_ok: float = 80.0
    hotspot_warn: float = 98.0
    hotspot_crit: float = 120.0
    hotspot_fail: float = 140.0

    # Relative ageing rate V breakpoints [dimensionless]
    # TODO-VERIFY: IEC 60076-7:2018 Clause 6.2
    ageing_ok: float = 1.0
    ageing_warn: float = 4.0
    ageing_crit: float = 16.0
    ageing_fail: float = 64.0

    # Internal thermal sub-score split (must sum to 1.0)
    # TODO-VERIFY: Engineering heuristic
    thermal_hotspot_share: float = 0.70
    thermal_ageing_share: float = 0.30

    # Total Dissolved Combustible Gas (TDCG) breakpoints [ppm]
    # TODO-VERIFY: IEEE C57.104-2019 / C57.104-2008 Condition 1-4
    tdcg_ok: float = 720.0
    tdcg_warn: float = 1920.0
    tdcg_crit: float = 4630.0
    tdcg_fail: float = 10000.0

    # Partial Discharge apparent charge breakpoints [pC]
    # TODO-VERIFY: IEC 60270 / utility PD diagnostic limits
    pd_ok: float = 100.0
    pd_warn: float = 300.0
    pd_crit: float = 1000.0
    pd_fail: float = 2500.0


@dataclass(frozen=True)
class SensorThreshold:
    """Warning/critical thresholds and hysteresis for a single monitored sensor."""

    part: str
    sensor: str
    unit: str
    warning: float
    critical: float
    hysteresis: float
    source: str


def default_sensor_thresholds() -> dict[str, SensorThreshold]:
    """Return default sensor thresholds keyed by sensor name."""
    return {
        "top_oil_temp": SensorThreshold(
            part="tank",
            sensor="top_oil_temp",
            unit="degC",
            warning=85.0,
            critical=105.0,
            hysteresis=2.0,
            # TODO-VERIFY: IEC 60076-7:2018 Table 1 / Table 2
            source="TODO-VERIFY: IEC 60076-7:2018 Table 1/2 (top-oil limits)",
        ),
        "hotspot_temp": SensorThreshold(
            part="winding",
            sensor="hotspot_temp",
            unit="degC",
            warning=98.0,
            critical=120.0,
            hysteresis=2.0,
            # TODO-VERIFY: IEC 60076-7:2018 Table 1 / Table 2
            source="TODO-VERIFY: IEC 60076-7:2018 Table 1/2 (hot-spot limits)",
        ),
        "ageing_rate": SensorThreshold(
            part="winding",
            sensor="ageing_rate",
            unit="p.u.",
            warning=4.0,
            critical=16.0,
            hysteresis=0.2,
            # TODO-VERIFY: IEC 60076-7:2018 Clause 6.2
            source="TODO-VERIFY: IEC 60076-7:2018 Clause 6.2",
        ),
        "tdcg": SensorThreshold(
            part="oil_conservator",
            sensor="tdcg",
            unit="ppm",
            warning=720.0,
            critical=1920.0,
            hysteresis=25.0,
            # TODO-VERIFY: IEEE C57.104-2019 / C57.104-2008 Condition 1-3
            source="TODO-VERIFY: IEEE C57.104-2019 (TDCG limits)",
        ),
        "h2": SensorThreshold(
            part="oil_conservator",
            sensor="h2",
            unit="ppm",
            warning=100.0,
            critical=700.0,
            hysteresis=10.0,
            # TODO-VERIFY: IEC 60599 / IEEE C57.104-2019 Table 1
            source="TODO-VERIFY: IEC 60599 / IEEE C57.104-2019 (H2 limits)",
        ),
        "c2h2": SensorThreshold(
            part="oil_conservator",
            sensor="c2h2",
            unit="ppm",
            warning=2.0,
            critical=35.0,
            hysteresis=0.5,
            # TODO-VERIFY: IEC 60599 / IEEE C57.104-2019 Table 1
            source="TODO-VERIFY: IEC 60599 / IEEE C57.104-2019 (C2H2 limits)",
        ),
        "pd_apparent_charge": SensorThreshold(
            part="bushing_hv",
            sensor="pd_apparent_charge",
            unit="pC",
            warning=300.0,
            critical=1000.0,
            hysteresis=20.0,
            # TODO-VERIFY: IEC 60270 / utility PD alarm limits
            source="TODO-VERIFY: IEC 60270 / utility PD alarm limits",
        ),
    }


@dataclass(frozen=True)
class DGALimits:
    """DGA normal concentration limits [ppm] and IEC 60599 ratio boundaries."""

    # Normal (90th percentile / Condition 1) gas limits [ppm]
    # TODO-VERIFY: IEC 60599:2015 Table A.1 / IEEE C57.104-2019 Table 1
    h2_normal: float = 100.0
    ch4_normal: float = 120.0
    c2h2_normal: float = 2.0
    c2h4_normal: float = 50.0
    c2h6_normal: float = 65.0
    co_normal: float = 350.0
    co2_normal: float = 2500.0

    # IEC 60599 ratio boundaries:
    # R1 = CH4 / H2, R2 = C2H2 / C2H4, R5 = C2H4 / C2H6
    # TODO-VERIFY: IEC 60599:2015 Table 1 (Dissolved gas ratio interpretation)
    r1_pd_max: float = 0.1
    r1_low: float = 0.1
    r1_high: float = 1.0
    r2_low: float = 0.1
    r2_mid: float = 0.6
    r2_high: float = 1.0
    r5_low: float = 0.2
    r5_mid: float = 1.0
    r5_high: float = 4.0

    # Small epsilon to avoid division by zero when computing gas ratios
    ratio_eps: float = 1e-6


@dataclass(frozen=True)
class RulesParams:
    """Rule engine and alert deduplication configuration."""

    # Grouping/deduplication window for identical (part, sensor, level) alerts [s]
    # TODO-VERIFY: Operational SCADA alarm shelving / dedup policy
    dedup_window_s: float = 300.0

    thresholds: dict[str, SensorThreshold] = field(
        default_factory=default_sensor_thresholds
    )
    dga_limits: DGALimits = field(default_factory=DGALimits)


DEFAULT_THERMAL_PARAMS = ThermalParams()
DEFAULT_HEALTH_WEIGHTS = HealthWeights()
DEFAULT_HEALTH_SCALE = HealthScaleParams()
DEFAULT_RULES_PARAMS = RulesParams()
