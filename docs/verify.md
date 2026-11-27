# Constants & Limits Requiring Verification (`TODO-VERIFY`)

Per the TwinGuard Honesty Rule, no unverified constants, limits, or ratios are treated as authoritative. Every placeholder in `backend/config/transformer_params.py` is listed below with its governing standard for engineering verification.

## 1. Thermal Model (`ThermalParams`)

| Constant | Placeholder Value | Unit | Standard / Source to Verify |
| --- | --- | --- | --- |
| `d_theta_or` | `55.0` | K | IEC 60076-7:2018 Table 5 (ONAN power transformer) |
| `R` | `6.0` | dimensionless | IEC 60076-7:2018 Table 5 (ONAN power transformer) |
| `x` | `0.8` | dimensionless | IEC 60076-7:2018 Table 5 (ONAN power transformer) |
| `y` | `1.3` | dimensionless | IEC 60076-7:2018 Table 5 (ONAN power transformer) |
| `H` | `1.3` | dimensionless | IEC 60076-7:2018 Table 5 (ONAN power transformer) |
| `g_r` | `17.0` | K | IEC 60076-7:2018 / transformer heat-run test report |
| `tau_o` | `12600.0` (210 min) | s | IEC 60076-7:2018 Table 5 (ONAN power transformer) |
| `tau_w` | `600.0` (10 min) | s | IEC 60076-7:2018 Table 5 (ONAN power transformer) |
| `rated_load_mva` | `20.0` | MVA | Asset nameplate specification (33/11 kV ONAN unit) |

*(Verified from spec / IEC 60076-7 Clause 6.2: `theta_h_ref = 98.0` degC, `ageing_doubling_k = 6.0` K for non-thermally-upgraded paper.)*

## 2. Health Scoring (`HealthWeights` & `HealthScaleParams`)

| Constant | Placeholder Value | Unit | Standard / Source to Verify |
| --- | --- | --- | --- |
| `HealthWeights.thermal` | `0.45` | weight | CIGRE TB 761 / utility asset health index weighting |
| `HealthWeights.dga` | `0.35` | weight | CIGRE TB 761 / utility asset health index weighting |
| `HealthWeights.pd` | `0.20` | weight | CIGRE TB 761 / utility asset health index weighting |
| `hotspot_ok / warn / crit / fail` | `80 / 98 / 120 / 140` | degC | IEC 60076-7:2018 Table 1 & Table 2 (normal / emergency loading) |
| `ageing_ok / warn / crit / fail` | `1 / 4 / 16 / 64` | p.u. | IEC 60076-7:2018 Clause 6.2 |
| `thermal_hotspot_share / ageing_share` | `0.70 / 0.30` | weight | Engineering heuristic |
| `tdcg_ok / warn / crit / fail` | `720 / 1920 / 4630 / 10000` | ppm | IEEE C57.104-2019 / C57.104-2008 Condition 1-4 |
| `pd_ok / warn / crit / fail` | `100 / 300 / 1000 / 2500` | pC | IEC 60270 / utility PD diagnostic limits |

## 3. Rules & Alert Thresholds (`default_sensor_thresholds`, `RulesParams`)

| Sensor | Warning | Critical | Hysteresis | Unit | Standard / Source to Verify |
| --- | --- | --- | --- | --- | --- |
| `top_oil_temp` | `85.0` | `105.0` | `2.0` | degC | IEC 60076-7:2018 Table 1 / Table 2 |
| `hotspot_temp` | `98.0` | `120.0` | `2.0` | degC | IEC 60076-7:2018 Table 1 / Table 2 |
| `ageing_rate` | `4.0` | `16.0` | `0.2` | p.u. | IEC 60076-7:2018 Clause 6.2 |
| `tdcg` | `720.0` | `1920.0` | `25.0` | ppm | IEEE C57.104-2019 / C57.104-2008 |
| `h2` | `100.0` | `700.0` | `10.0` | ppm | IEC 60599 / IEEE C57.104-2019 Table 1 |
| `c2h2` | `2.0` | `35.0` | `0.5` | ppm | IEC 60599 / IEEE C57.104-2019 Table 1 |
| `pd_apparent_charge` | `300.0` | `1000.0` | `20.0` | pC | IEC 60270 / utility PD alarm limits |
| `dedup_window_s` | `300.0` | - | - | s | Operational SCADA alarm shelving / dedup policy |

## 4. DGA Normal Limits & Ratio Boundaries (`DGALimits`)

| Constant | Placeholder Value | Unit | Standard / Source to Verify |
| --- | --- | --- | --- |
| `h2_normal` | `100.0` | ppm | IEC 60599:2015 Table A.1 / IEEE C57.104-2019 Table 1 |
| `ch4_normal` | `120.0` | ppm | IEC 60599:2015 Table A.1 / IEEE C57.104-2019 Table 1 |
| `c2h2_normal` | `2.0` | ppm | IEC 60599:2015 Table A.1 / IEEE C57.104-2019 Table 1 |
| `c2h4_normal` | `50.0` | ppm | IEC 60599:2015 Table A.1 / IEEE C57.104-2019 Table 1 |
| `c2h6_normal` | `65.0` | ppm | IEC 60599:2015 Table A.1 / IEEE C57.104-2019 Table 1 |
| `co_normal` | `350.0` | ppm | IEC 60599:2015 Table A.1 / IEEE C57.104-2019 Table 1 |
| `co2_normal` | `2500.0` | ppm | IEC 60599:2015 Table A.1 / IEEE C57.104-2019 Table 1 |
| `r1_pd_max, r1_low, r1_high` | `0.1, 0.1, 1.0` | ratio | IEC 60599:2015 Table 1 |
| `r2_low, r2_mid, r2_high` | `0.1, 0.6, 1.0` | ratio | IEC 60599:2015 Table 1 |
| `r5_low, r5_mid, r5_high` | `0.2, 1.0, 4.0` | ratio | IEC 60599:2015 Table 1 |
