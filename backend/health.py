"""Deterministic asset health scoring with per-factor attribution."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from backend.config.transformer_params import (
    DEFAULT_HEALTH_SCALE,
    DEFAULT_HEALTH_WEIGHTS,
    HealthScaleParams,
    HealthWeights,
)


@dataclass(frozen=True)
class DGAReading:
    """Dissolved gas concentrations in transformer oil [ppm]."""

    h2: float = 0.0
    ch4: float = 0.0
    c2h2: float = 0.0
    c2h4: float = 0.0
    c2h6: float = 0.0
    co: float = 0.0
    co2: float = 0.0

    @property
    def tdcg(self) -> float:
        """Total Dissolved Combustible Gas [ppm] (excludes non-combustible CO2)."""
        return self.h2 + self.ch4 + self.c2h2 + self.c2h4 + self.c2h6 + self.co


@dataclass(frozen=True)
class FactorContribution:
    """Contribution of a single health factor to the overall score."""

    factor: str
    sub_score: float
    weight: float
    reduction: float


@dataclass(frozen=True)
class HealthResult:
    """Fused health score (0-100) and per-factor penalty breakdown."""

    score: float
    sub_scores: dict[str, float]
    contributions: dict[str, FactorContribution]


def _piecewise_score(
    value: float,
    ok: float,
    warn: float,
    crit: float,
    fail: float,
) -> float:
    """Monotonically non-increasing piecewise-linear score mapping to [0, 100]."""
    if value <= ok:
        return 100.0
    if value <= warn:
        return 100.0 - 40.0 * ((value - ok) / (warn - ok))
    if value <= crit:
        return 60.0 - 40.0 * ((value - warn) / (crit - warn))
    if value <= fail:
        return 20.0 - 20.0 * ((value - crit) / (fail - crit))
    return 0.0


def compute_thermal_subscore(
    theta_h: float,
    ageing_rate: float,
    scale: HealthScaleParams = DEFAULT_HEALTH_SCALE,
) -> float:
    """Compute thermal sub-score (0-100) from hot-spot temperature and ageing rate."""
    if ageing_rate < 0.0:
        raise ValueError(f"ageing_rate must be non-negative, got {ageing_rate}")
    hs_score = _piecewise_score(
        theta_h,
        scale.hotspot_ok,
        scale.hotspot_warn,
        scale.hotspot_crit,
        scale.hotspot_fail,
    )
    ag_score = _piecewise_score(
        ageing_rate,
        scale.ageing_ok,
        scale.ageing_warn,
        scale.ageing_crit,
        scale.ageing_fail,
    )
    return scale.thermal_hotspot_share * hs_score + scale.thermal_ageing_share * ag_score


def _extract_tdcg(dga: DGAReading | Mapping[str, float]) -> float:
    if isinstance(dga, DGAReading):
        return dga.tdcg
    if "tdcg" in dga:
        return float(dga["tdcg"])
    combustible_keys = ("h2", "ch4", "c2h2", "c2h4", "c2h6", "co")
    return sum(float(dga.get(k, 0.0)) for k in combustible_keys)


def compute_dga_subscore(
    dga: DGAReading | Mapping[str, float],
    scale: HealthScaleParams = DEFAULT_HEALTH_SCALE,
) -> float:
    """Compute DGA sub-score (0-100) from TDCG [ppm]."""
    tdcg = _extract_tdcg(dga)
    if tdcg < 0.0:
        raise ValueError(f"TDCG must be non-negative, got {tdcg}")
    return _piecewise_score(
        tdcg,
        scale.tdcg_ok,
        scale.tdcg_warn,
        scale.tdcg_crit,
        scale.tdcg_fail,
    )


def compute_pd_subscore(
    pd_pc: float,
    scale: HealthScaleParams = DEFAULT_HEALTH_SCALE,
) -> float:
    """Compute partial discharge sub-score (0-100) from apparent charge [pC]."""
    if pd_pc < 0.0:
        raise ValueError(f"pd_pc must be non-negative, got {pd_pc}")
    return _piecewise_score(
        pd_pc,
        scale.pd_ok,
        scale.pd_warn,
        scale.pd_crit,
        scale.pd_fail,
    )


def compute_health_score(
    theta_h: float,
    ageing_rate: float,
    dga: DGAReading | Mapping[str, float],
    pd_pc: float,
    weights: HealthWeights = DEFAULT_HEALTH_WEIGHTS,
    scale: HealthScaleParams = DEFAULT_HEALTH_SCALE,
) -> HealthResult:
    """Compute fused health score (0-100) and per-factor score reductions."""
    total_weight = weights.thermal + weights.dga + weights.pd
    if abs(total_weight - 1.0) > 1e-6:
        raise ValueError(f"HealthWeights must sum to 1.0, got {total_weight}")

    sub_scores = {
        "thermal": compute_thermal_subscore(theta_h, ageing_rate, scale),
        "dga": compute_dga_subscore(dga, scale),
        "pd": compute_pd_subscore(pd_pc, scale),
    }
    weight_map = {
        "thermal": weights.thermal,
        "dga": weights.dga,
        "pd": weights.pd,
    }

    contributions: dict[str, FactorContribution] = {}
    score = 0.0
    for name, s in sub_scores.items():
        w = weight_map[name]
        reduction = w * (100.0 - s)
        contributions[name] = FactorContribution(
            factor=name,
            sub_score=s,
            weight=w,
            reduction=reduction,
        )
        score += w * s

    score = max(0.0, min(100.0, score))
    return HealthResult(
        score=score,
        sub_scores=sub_scores,
        contributions=contributions,
    )
