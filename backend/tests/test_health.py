"""Unit tests for backend.health (fused score and factor attribution)."""

from __future__ import annotations

import pytest

from backend.config.transformer_params import DEFAULT_HEALTH_SCALE, DEFAULT_HEALTH_WEIGHTS
from backend.health import DGAReading, compute_health_score


def test_health_score_healthy_baseline() -> None:
    res = compute_health_score(
        theta_h=75.0,
        ageing_rate=0.5,
        dga=DGAReading(h2=20.0, ch4=30.0, co=100.0),
        pd_pc=50.0,
    )
    assert res.score == pytest.approx(100.0)
    assert all(c.reduction == pytest.approx(0.0) for c in res.contributions.values())


def test_health_score_at_warning_breakpoints_hand_calculated() -> None:
    scale = DEFAULT_HEALTH_SCALE
    weights = DEFAULT_HEALTH_WEIGHTS
    # Every input exactly at its *_warn breakpoint -> every sub-score == 60.0
    res = compute_health_score(
        theta_h=scale.hotspot_warn,
        ageing_rate=scale.ageing_warn,
        dga={"tdcg": scale.tdcg_warn},
        pd_pc=scale.pd_warn,
        weights=weights,
        scale=scale,
    )
    assert res.sub_scores["thermal"] == pytest.approx(60.0)
    assert res.sub_scores["dga"] == pytest.approx(60.0)
    assert res.sub_scores["pd"] == pytest.approx(60.0)
    assert res.score == pytest.approx(60.0)

    # Reductions: weight * (100 - 60) = weight * 40
    assert res.contributions["thermal"].reduction == pytest.approx(weights.thermal * 40.0)
    assert res.contributions["dga"].reduction == pytest.approx(weights.dga * 40.0)
    assert res.contributions["pd"].reduction == pytest.approx(weights.pd * 40.0)

    total_reduction = sum(c.reduction for c in res.contributions.values())
    assert 100.0 - total_reduction == pytest.approx(res.score)


def test_health_score_severe_failure() -> None:
    res = compute_health_score(
        theta_h=160.0,
        ageing_rate=100.0,
        dga={"tdcg": 15000.0},
        pd_pc=3000.0,
    )
    assert res.score == pytest.approx(0.0)
    total_reduction = sum(c.reduction for c in res.contributions.values())
    assert total_reduction == pytest.approx(100.0)


def test_health_score_monotonic_worse_inputs_never_raise_score() -> None:
    baseline = compute_health_score(
        theta_h=90.0,
        ageing_rate=1.5,
        dga=DGAReading(h2=150.0, ch4=200.0, c2h4=100.0, co=400.0),
        pd_pc=200.0,
    )

    worse_thermal = compute_health_score(
        theta_h=115.0,
        ageing_rate=8.0,
        dga=DGAReading(h2=150.0, ch4=200.0, c2h4=100.0, co=400.0),
        pd_pc=200.0,
    )
    assert worse_thermal.score <= baseline.score
    assert worse_thermal.contributions["thermal"].reduction >= baseline.contributions["thermal"].reduction

    worse_dga = compute_health_score(
        theta_h=90.0,
        ageing_rate=1.5,
        dga=DGAReading(h2=1000.0, ch4=1200.0, c2h4=800.0, co=1000.0),
        pd_pc=200.0,
    )
    assert worse_dga.score <= baseline.score
    assert worse_dga.contributions["dga"].reduction >= baseline.contributions["dga"].reduction

    worse_pd = compute_health_score(
        theta_h=90.0,
        ageing_rate=1.5,
        dga=DGAReading(h2=150.0, ch4=200.0, c2h4=100.0, co=400.0),
        pd_pc=900.0,
    )
    assert worse_pd.score <= baseline.score
    assert worse_pd.contributions["pd"].reduction >= baseline.contributions["pd"].reduction
