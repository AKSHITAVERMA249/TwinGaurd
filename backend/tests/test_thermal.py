"""Unit tests for backend.thermal (IEC 60076-7 style ONAN thermal model)."""

from __future__ import annotations

import math

import pytest

from backend.config.transformer_params import DEFAULT_THERMAL_PARAMS, ThermalParams
from backend.thermal import (
    initial_thermal_state,
    loss_of_life_hours,
    per_unit_load,
    relative_ageing_rate,
    steady_state_hotspot_gradient,
    steady_state_top_oil_rise,
    step,
)


def test_per_unit_load() -> None:
    assert per_unit_load(20.0, 20.0) == pytest.approx(1.0)
    assert per_unit_load(10.0, 20.0) == pytest.approx(0.5)
    with pytest.raises(ValueError):
        per_unit_load(10.0, 0.0)
    with pytest.raises(ValueError):
        per_unit_load(-1.0, 20.0)


def test_ageing_rate_hand_calculated() -> None:
    assert relative_ageing_rate(98.0) == pytest.approx(1.0)
    assert relative_ageing_rate(110.0) == pytest.approx(4.0)
    assert relative_ageing_rate(86.0) == pytest.approx(0.25)


def test_steady_state_k1_long_time() -> None:
    params = DEFAULT_THERMAL_PARAMS
    ambient = 25.0
    state = initial_thermal_state(ambient=ambient, K=0.0, steady_state=False, params=params)

    # Run for 20 * tau_o in 600s steps
    dt = 600.0
    steps = int((20.0 * params.tau_o) / dt)
    for _ in range(steps):
        state = step(state, K=1.0, ambient=ambient, dt=dt, params=params)

    top_oil_rise = state.theta_top_oil - ambient
    assert top_oil_rise == pytest.approx(params.d_theta_or, rel=1e-6)

    expected_hotspot = ambient + params.d_theta_or + params.H * params.g_r
    assert state.theta_h == pytest.approx(expected_hotspot, rel=1e-6)


def test_step_response_one_tau_o() -> None:
    params = DEFAULT_THERMAL_PARAMS
    ambient = 20.0
    state = initial_thermal_state(ambient=ambient, K=0.0, steady_state=False, params=params)

    # Single step of exactly one tau_o at K=1.0
    next_state = step(state, K=1.0, ambient=ambient, dt=params.tau_o, params=params)
    rise = next_state.theta_top_oil - ambient
    expected_fraction = 1.0 - math.exp(-1.0)  # ~0.6321205588
    assert rise == pytest.approx(expected_fraction * params.d_theta_or, rel=1e-9)
    assert rise / params.d_theta_or == pytest.approx(0.6321205588, abs=1e-6)


def test_monotonic_steady_state_hotspot_with_load() -> None:
    params = ThermalParams()
    ambient = 30.0
    loads = [0.0, 0.25, 0.5, 0.75, 1.0, 1.2, 1.5]
    hotspots = [
        ambient + steady_state_top_oil_rise(k, params) + steady_state_hotspot_gradient(k, params)
        for k in loads
    ]
    for earlier, later in zip(hotspots, hotspots[1:]):
        assert later >= earlier


def test_loss_of_life_accumulation() -> None:
    # Constant 98 C -> V = 1.0 -> 1 hour = 1.0 aged hour
    assert loss_of_life_hours(1.0, 3600.0) == pytest.approx(1.0)
    # Constant 110 C -> V = 4.0 -> 0.5 hour = 2.0 aged hours
    assert loss_of_life_hours(4.0, 1800.0) == pytest.approx(2.0)

    # Verify running state accumulation when already at steady-state 98 C
    params = DEFAULT_THERMAL_PARAMS
    # Choose ambient so steady-state theta_h == 98.0 at K=1.0
    ambient_for_98 = 98.0 - (params.d_theta_or + params.H * params.g_r)
    state = initial_thermal_state(ambient=ambient_for_98, K=1.0, steady_state=True, params=params)
    assert state.theta_h == pytest.approx(98.0)
    state = step(state, K=1.0, ambient=ambient_for_98, dt=3600.0, params=params)
    assert state.loss_of_life_hours == pytest.approx(1.0, rel=1e-9)
    assert state.elapsed_s == pytest.approx(3600.0)


def test_step_validation_and_zero_dt() -> None:
    state = initial_thermal_state(ambient=25.0, K=0.5)
    assert step(state, K=0.5, ambient=25.0, dt=0.0) == state
    with pytest.raises(ValueError):
        step(state, K=-0.1, ambient=25.0, dt=10.0)
    with pytest.raises(ValueError):
        step(state, K=0.5, ambient=25.0, dt=-1.0)
