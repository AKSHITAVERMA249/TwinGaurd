"""IEC 60076-7 style thermal loading model for an ONAN power transformer."""

from __future__ import annotations

import math
from dataclasses import dataclass

from backend.config.transformer_params import DEFAULT_THERMAL_PARAMS, ThermalParams


@dataclass(frozen=True)
class ThermalState:
    """Instantaneous thermal and ageing state of the transformer."""

    theta_top_oil: float
    d_theta_h: float
    theta_h: float
    ageing_rate: float
    loss_of_life_hours: float
    elapsed_s: float = 0.0


def per_unit_load(load: float, rated_load: float) -> float:
    """Compute per-unit load K = load / rated_load."""
    if rated_load <= 0.0:
        raise ValueError(f"rated_load must be positive, got {rated_load}")
    if load < 0.0:
        raise ValueError(f"load must be non-negative, got {load}")
    return load / rated_load


def steady_state_top_oil_rise(
    K: float,
    params: ThermalParams = DEFAULT_THERMAL_PARAMS,
) -> float:
    """Steady-state top-oil temperature rise over ambient [K].

    d_theta_o = d_theta_or * ((1 + R * K^2) / (1 + R))^x
    """
    if K < 0.0:
        raise ValueError(f"Per-unit load K must be non-negative, got {K}")
    ratio = (1.0 + params.R * (K ** 2)) / (1.0 + params.R)
    return params.d_theta_or * (ratio ** params.x)


def steady_state_hotspot_gradient(
    K: float,
    params: ThermalParams = DEFAULT_THERMAL_PARAMS,
) -> float:
    """Steady-state winding hot-spot rise over top-oil [K].

    d_theta_h = H * g_r * K^y
    """
    if K < 0.0:
        raise ValueError(f"Per-unit load K must be non-negative, got {K}")
    return params.H * params.g_r * (K ** params.y)


def relative_ageing_rate(
    theta_h: float,
    params: ThermalParams = DEFAULT_THERMAL_PARAMS,
) -> float:
    """Relative thermal ageing rate V for non-thermally-upgraded paper.

    V = 2 ** ((theta_h - 98) / 6)
    """
    exponent = (theta_h - params.theta_h_ref) / params.ageing_doubling_k
    return 2.0 ** exponent


def loss_of_life_hours(ageing_rate: float, dt_seconds: float) -> float:
    """Equivalent aged hours accumulated at constant ageing_rate over dt_seconds."""
    if dt_seconds < 0.0:
        raise ValueError(f"dt_seconds must be non-negative, got {dt_seconds}")
    return ageing_rate * (dt_seconds / 3600.0)


def integrate_loss_of_life(
    v_prev: float,
    v_curr: float,
    dt_seconds: float,
) -> float:
    """Trapezoidal integration of relative ageing rate V over dt_seconds [hours]."""
    if dt_seconds < 0.0:
        raise ValueError(f"dt_seconds must be non-negative, got {dt_seconds}")
    return 0.5 * (v_prev + v_curr) * (dt_seconds / 3600.0)


def initial_thermal_state(
    ambient: float,
    K: float = 0.0,
    steady_state: bool = True,
    params: ThermalParams = DEFAULT_THERMAL_PARAMS,
) -> ThermalState:
    """Create an initial ThermalState at ambient or steady-state for load K."""
    if steady_state:
        theta_top_oil = ambient + steady_state_top_oil_rise(K, params)
        d_theta_h = steady_state_hotspot_gradient(K, params)
    else:
        theta_top_oil = ambient
        d_theta_h = 0.0
    theta_h = theta_top_oil + d_theta_h
    v = relative_ageing_rate(theta_h, params)
    return ThermalState(
        theta_top_oil=theta_top_oil,
        d_theta_h=d_theta_h,
        theta_h=theta_h,
        ageing_rate=v,
        loss_of_life_hours=0.0,
        elapsed_s=0.0,
    )


def step(
    state: ThermalState,
    K: float,
    ambient: float,
    dt: float,
    params: ThermalParams = DEFAULT_THERMAL_PARAMS,
) -> ThermalState:
    """Advance the thermal model by dt seconds using exact discrete exponential steps."""
    if dt < 0.0:
        raise ValueError(f"dt must be non-negative, got {dt}")
    if K < 0.0:
        raise ValueError(f"Per-unit load K must be non-negative, got {K}")
    if params.tau_o <= 0.0 or params.tau_w <= 0.0:
        raise ValueError("Time constants tau_o and tau_w must be positive")

    if dt == 0.0:
        return state

    theta_o_ss = ambient + steady_state_top_oil_rise(K, params)
    alpha_o = 1.0 - math.exp(-dt / params.tau_o)
    new_theta_top_oil = state.theta_top_oil + (theta_o_ss - state.theta_top_oil) * alpha_o

    d_theta_h_ss = steady_state_hotspot_gradient(K, params)
    alpha_w = 1.0 - math.exp(-dt / params.tau_w)
    new_d_theta_h = state.d_theta_h + (d_theta_h_ss - state.d_theta_h) * alpha_w

    new_theta_h = new_theta_top_oil + new_d_theta_h
    new_v = relative_ageing_rate(new_theta_h, params)
    lol_inc = integrate_loss_of_life(state.ageing_rate, new_v, dt)

    return ThermalState(
        theta_top_oil=new_theta_top_oil,
        d_theta_h=new_d_theta_h,
        theta_h=new_theta_h,
        ageing_rate=new_v,
        loss_of_life_hours=state.loss_of_life_hours + lol_inc,
        elapsed_s=state.elapsed_s + dt,
    )
