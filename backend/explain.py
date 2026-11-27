"""Deterministic rule-based explanation engine for TwinGuard (Phase 6A)."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Mapping

ALERT_PART_TO_CANONICAL: dict[str, str] = {
    "bushing_hv": "bushing_hv_1",
    "oil_conservator": "conservator",
    "winding": "winding_hv",
}


@dataclass(frozen=True)
class ActionEntry:
    action: str
    urgency: str
    source: str


EXPLANATION_TEMPLATES: dict[str, str] = {
    "TANK_TOP_OIL_TEMP_WARNING": "Top-oil temperature is {value} {unit} (warning limit {threshold} {unit}).",
    "TANK_TOP_OIL_TEMP_CRITICAL": "Top-oil temperature reached {value} {unit}, exceeding critical limit {threshold} {unit}.",
    "WINDING_HOTSPOT_TEMP_WARNING": "HV winding hot-spot is {value} {unit} (warning limit {threshold} {unit}).",
    "WINDING_HOTSPOT_TEMP_CRITICAL": "HV winding hot-spot reached {value} {unit}, exceeding critical limit {threshold} {unit}.",
    "WINDING_AGEING_RATE_WARNING": "Relative insulation ageing rate is {value} {unit} (warning limit {threshold} {unit}).",
    "WINDING_AGEING_RATE_CRITICAL": "Relative insulation ageing rate reached {value} {unit}, exceeding critical limit {threshold} {unit}.",
    "OIL_CONSERVATOR_TDCG_WARNING": "Total dissolved combustible gas (TDCG) is {value} {unit} (warning limit {threshold} {unit}).",
    "OIL_CONSERVATOR_TDCG_CRITICAL": "Total dissolved combustible gas (TDCG) reached {value} {unit}, exceeding critical limit {threshold} {unit}.",
    "OIL_CONSERVATOR_H2_WARNING": "Dissolved hydrogen (H2) is {value} {unit} (warning limit {threshold} {unit}).",
    "OIL_CONSERVATOR_H2_CRITICAL": "Dissolved hydrogen (H2) reached {value} {unit}, exceeding critical limit {threshold} {unit}.",
    "OIL_CONSERVATOR_C2H2_WARNING": "Dissolved acetylene (C2H2) is {value} {unit} (warning limit {threshold} {unit}).",
    "OIL_CONSERVATOR_C2H2_CRITICAL": "Dissolved acetylene (C2H2) reached {value} {unit}, exceeding critical limit {threshold} {unit}.",
    "BUSHING_HV_PD_APPARENT_CHARGE_WARNING": "HV bushing partial discharge is {value} {unit} (warning limit {threshold} {unit}).",
    "BUSHING_HV_PD_APPARENT_CHARGE_CRITICAL": "HV bushing partial discharge reached {value} {unit}, exceeding critical limit {threshold} {unit}.",
    "DGA_NORMAL": "Dissolved gas concentrations are within normal background limits.",
    "DGA_FAULT_PD": "DGA ratios indicate partial discharge (PD) activity in oil/insulation.",
    "DGA_FAULT_D1": "DGA ratios indicate low-energy electrical discharge (D1).",
    "DGA_FAULT_D2": "DGA ratios indicate high-energy electrical arcing (D2).",
    "DGA_FAULT_T1": "DGA ratios indicate a low-temperature thermal fault (T1).",
    "DGA_FAULT_T2": "DGA ratios indicate a medium-temperature thermal fault (T2).",
    "DGA_FAULT_T3": "DGA ratios indicate a high-temperature thermal fault (T3).",
    "DGA_FAULT_INDETERMINATE": "Dissolved gases are elevated; ratio pattern is indeterminate.",
}

RECOMMENDED_ACTIONS: dict[str, ActionEntry] = {
    "TANK_TOP_OIL_TEMP_WARNING": ActionEntry(
        action="Inspect radiator oil flow, fan operation, and ambient cooling airflow.",
        urgency="MEDIUM",
        source="TODO-VERIFY: IEC 60076-7 normal/cyclic loading guidance",
    ),
    "TANK_TOP_OIL_TEMP_CRITICAL": ActionEntry(
        action="Reduce transformer load and verify cooling bank operation immediately.",
        urgency="HIGH",
        source="TODO-VERIFY: IEC 60076-7 emergency loading limits",
    ),
    "WINDING_HOTSPOT_TEMP_WARNING": ActionEntry(
        action="Monitor load profile and verify cooling system efficiency.",
        urgency="MEDIUM",
        source="TODO-VERIFY: IEC 60076-7 winding hot-spot guidance",
    ),
    "WINDING_HOTSPOT_TEMP_CRITICAL": ActionEntry(
        action="Initiate load shedding or transfer load; inspect cooling bank.",
        urgency="HIGH",
        source="TODO-VERIFY: IEC 60076-7 emergency hot-spot limits",
    ),
    "WINDING_AGEING_RATE_WARNING": ActionEntry(
        action="Track cumulative loss of life and plan load reduction.",
        urgency="MEDIUM",
        source="TODO-VERIFY: IEC 60076-7 Clause 6.2",
    ),
    "WINDING_AGEING_RATE_CRITICAL": ActionEntry(
        action="Reduce load promptly to halt accelerated paper insulation ageing.",
        urgency="HIGH",
        source="TODO-VERIFY: IEC 60076-7 Clause 6.2",
    ),
    "OIL_CONSERVATOR_TDCG_WARNING": ActionEntry(
        action="Schedule laboratory DGA oil sample and increase sampling frequency.",
        urgency="MEDIUM",
        source="TODO-VERIFY: IEEE C57.104-2019 Condition 2/3 action",
    ),
    "OIL_CONSERVATOR_TDCG_CRITICAL": ActionEntry(
        action="Perform immediate laboratory DGA confirmation and evaluate de-energization.",
        urgency="HIGH",
        source="TODO-VERIFY: IEEE C57.104-2019 Condition 4 action",
    ),
    "OIL_CONSERVATOR_H2_WARNING": ActionEntry(
        action="Monitor H2 trend and correlate with partial discharge readings.",
        urgency="MEDIUM",
        source="TODO-VERIFY: IEC 60599 / IEEE C57.104-2019",
    ),
    "OIL_CONSERVATOR_H2_CRITICAL": ActionEntry(
        action="Sample oil for confirmatory DGA and inspect for active discharge.",
        urgency="HIGH",
        source="TODO-VERIFY: IEC 60599 / IEEE C57.104-2019",
    ),
    "OIL_CONSERVATOR_C2H2_WARNING": ActionEntry(
        action="Investigate for incipient arcing; verify Buchholz relay and OLTC compartment.",
        urgency="HIGH",
        source="TODO-VERIFY: IEC 60599 / IEEE C57.104-2019 (C2H2 flag)",
    ),
    "OIL_CONSERVATOR_C2H2_CRITICAL": ActionEntry(
        action="Assess immediate outage for internal inspection; acetylene indicates arcing.",
        urgency="CRITICAL",
        source="TODO-VERIFY: IEC 60599 / IEEE C57.104-2019 (C2H2 critical)",
    ),
    "BUSHING_HV_PD_APPARENT_CHARGE_WARNING": ActionEntry(
        action="Schedule offline tan-delta and partial discharge diagnostic test on HV bushing.",
        urgency="MEDIUM",
        source="TODO-VERIFY: IEC 60270 / IEC 60137",
    ),
    "BUSHING_HV_PD_APPARENT_CHARGE_CRITICAL": ActionEntry(
        action="Inspect HV bushing insulation immediately; high PD risks flashover.",
        urgency="CRITICAL",
        source="TODO-VERIFY: IEC 60270 / IEC 60137",
    ),
    "DGA_NORMAL": ActionEntry(
        action="Continue routine monitoring.",
        urgency="LOW",
        source="IEC 60599 / IEEE C57.104-2019",
    ),
    "DGA_FAULT_PD": ActionEntry(
        action="Correlate with bushing PD sensors and schedule oil DGA verification.",
        urgency="MEDIUM",
        source="TODO-VERIFY: IEC 60599 Table 1",
    ),
    "DGA_FAULT_D1": ActionEntry(
        action="Inspect for low-energy sparking/tracking and confirm with lab DGA.",
        urgency="HIGH",
        source="TODO-VERIFY: IEC 60599 Table 1",
    ),
    "DGA_FAULT_D2": ActionEntry(
        action="Evaluate immediate de-energization and internal arcing inspection.",
        urgency="CRITICAL",
        source="TODO-VERIFY: IEC 60599 Table 1",
    ),
    "DGA_FAULT_T1": ActionEntry(
        action="Check cooling circulation and monitor hot-spot trend.",
        urgency="MEDIUM",
        source="TODO-VERIFY: IEC 60599 Table 1",
    ),
    "DGA_FAULT_T2": ActionEntry(
        action="Inspect tap changer/winding connections and increase DGA frequency.",
        urgency="HIGH",
        source="TODO-VERIFY: IEC 60599 Table 1",
    ),
    "DGA_FAULT_T3": ActionEntry(
        action="Investigate severe local overheating; schedule urgent diagnostic outage.",
        urgency="HIGH",
        source="TODO-VERIFY: IEC 60599 Table 1",
    ),
    "DGA_FAULT_INDETERMINATE": ActionEntry(
        action="Draw laboratory DGA sample to clarify gas ratio trend.",
        urgency="MEDIUM",
        source="TODO-VERIFY: IEC 60599",
    ),
}


def _canonical_part(part: str) -> str:
    return ALERT_PART_TO_CANONICAL.get(part, part)


def _cross_sensor_context(state: Mapping[str, Any], part_id: str) -> list[str]:
    notes: list[str] = []
    parts = state.get("parts", {})
    load_val = parts.get("site", {}).get("readings", {}).get("load_pu", {}).get("value")
    hotspot_val = parts.get("winding_hv", {}).get("readings", {}).get("hotspot_temp", {}).get("value")
    rad_in = parts.get("radiator_bank", {}).get("readings", {}).get("radiator_inlet_temp", {}).get("value")
    rad_out = parts.get("radiator_bank", {}).get("readings", {}).get("radiator_outlet_temp", {}).get("value")

    if part_id in ("overall", "winding_hv", "tank") and hotspot_val is not None and load_val is not None:
        if hotspot_val >= 98.0 and load_val >= 1.0:
            notes.append(
                f"Cross-sensor context: hot-spot ({hotspot_val} °C) is elevated alongside high load ({load_val} p.u.), indicating load-driven heating."
            )
        elif hotspot_val >= 98.0 and load_val < 0.9:
            notes.append(
                f"Cross-sensor context: hot-spot ({hotspot_val} °C) is elevated despite moderate/low load ({load_val} p.u.), suggesting cooling degradation."
            )

    if part_id in ("overall", "radiator_bank", "tank") and rad_in is not None and rad_out is not None:
        if rad_in - rad_out < 5.0 and rad_in >= 80.0:
            notes.append(
                f"Cross-sensor context: radiator inlet ({rad_in} °C) and outlet ({rad_out} °C) have a narrow differential, consistent with reduced cooling."
            )
    return notes


def build_rule_explanation(
    part_id: str,
    state: Mapping[str, Any],
) -> dict[str, Any]:
    """Build a deterministic rule-based explanation for a part_id or 'overall'."""
    parts = state.get("parts", {})
    health = state.get("health", {"score": 100.0, "factors": []})
    alerts = state.get("alerts_active", [])

    if part_id != "overall" and part_id not in parts:
        raise KeyError(f"Unknown part_id '{part_id}' in state")

    # Filter alerts for this part (or all for overall)
    relevant_alerts = [
        a for a in alerts
        if part_id == "overall" or _canonical_part(str(a.get("part", ""))) == part_id
    ]

    # Collect data quality badges
    qualities: set[str] = set()
    if part_id == "overall":
        for pdata in parts.values():
            for r in pdata.get("readings", {}).values():
                if "quality" in r:
                    qualities.add(str(r["quality"]))
        status = "CRITICAL" if any(a.get("level") == "CRITICAL" for a in alerts) else (
            "WARNING" if any(a.get("level") == "WARNING" for a in alerts) else "NORMAL"
        )
    else:
        pdata = parts[part_id]
        status = str(pdata.get("status", "NORMAL"))
        for r in pdata.get("readings", {}).values():
            if "quality" in r:
                qualities.add(str(r["quality"]))

    contributing_factors: list[dict[str, Any]] = []
    sentences: list[str] = []
    actions: list[dict[str, str]] = []
    seen_action_codes: set[str] = set()

    if part_id == "overall":
        sentences.append(f"Overall asset health is {health.get('score', 100.0)} / 100 ({status}).")
        for f in health.get("factors", []):
            if float(f.get("reduction", 0.0)) > 0.0:
                contributing_factors.append({
                    "type": "health_factor",
                    "factor": f["factor"],
                    "sub_score": f["sub_score"],
                    "weight": f["weight"],
                    "reduction": f["reduction"],
                })

    for a in relevant_alerts:
        code = str(a.get("reason_code", ""))
        contributing_factors.append({
            "type": "alert",
            "part": _canonical_part(str(a.get("part", ""))),
            "sensor": a.get("sensor"),
            "level": a.get("level"),
            "value": a.get("value"),
            "unit": a.get("unit"),
            "threshold": a.get("threshold"),
            "reason_code": code,
        })
        tmpl = EXPLANATION_TEMPLATES.get(code)
        if tmpl:
            sentences.append(
                tmpl.format(
                    value=a.get("value"),
                    unit=a.get("unit"),
                    threshold=a.get("threshold"),
                )
            )
        if code in RECOMMENDED_ACTIONS and code not in seen_action_codes:
            seen_action_codes.add(code)
            actions.append({"reason_code": code, **asdict(RECOMMENDED_ACTIONS[code])})

        # DGA fault-type hint from alert details
        fault_code = a.get("details", {}).get("fault_reason_code") if isinstance(a.get("details"), dict) else None
        if fault_code and fault_code in EXPLANATION_TEMPLATES and fault_code not in seen_action_codes:
            seen_action_codes.add(fault_code)
            sentences.append(EXPLANATION_TEMPLATES[fault_code])
            if fault_code in RECOMMENDED_ACTIONS:
                actions.append({"reason_code": fault_code, **asdict(RECOMMENDED_ACTIONS[fault_code])})

    sentences.extend(_cross_sensor_context(state, part_id))

    if not relevant_alerts and status == "NORMAL":
        if part_id == "overall":
            sentences.append("All monitored parts are within normal operating limits.")
        else:
            sentences.append(f"{part_id} is operating within normal limits with no active alerts.")

    summary = " ".join(sentences)
    return {
        "part_id": part_id,
        "status": status,
        "ts": state.get("ts"),
        "provenance": "RULE-BASED",
        "summary_template": summary,
        "summary_text": summary,
        "rule_based_text": summary,
        "contributing_factors": contributing_factors,
        "recommended_actions": actions,
        "data_quality": sorted(qualities),
        "health": health,
    }
