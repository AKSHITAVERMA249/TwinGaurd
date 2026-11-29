"""Unit tests for backend.rules (thresholds, hysteresis, dedup, DGA fault hints)."""

from __future__ import annotations

from backend.config.transformer_params import DEFAULT_RULES_PARAMS
from backend.rules import RuleEngine, classify_dga_fault


def test_hysteresis_prevents_flapping_at_warning() -> None:
    engine = RuleEngine(DEFAULT_RULES_PARAMS)
    # hotspot_temp: warning=98.0, critical=120.0, hysteresis=2.0
    assert engine.evaluate_sensor("hotspot_temp", 97.5, timestamp_s=0.0) is None
    assert engine.get_sensor_level("hotspot_temp") == "NORMAL"

    # Cross warning -> WARNING
    a1 = engine.evaluate_sensor("hotspot_temp", 98.5, timestamp_s=10.0)
    assert a1 is not None
    assert a1.level == "WARNING"
    assert engine.get_sensor_level("hotspot_temp") == "WARNING"

    # Hover below 98.0 but above (98.0 - 2.0 = 96.0) -> stays WARNING, no flap
    a2 = engine.evaluate_sensor("hotspot_temp", 97.0, timestamp_s=20.0)
    assert a2 is not None
    assert a2.level == "WARNING"
    assert engine.get_sensor_level("hotspot_temp") == "WARNING"

    # Cross back above 98.0 -> still same grouped WARNING alert (count incremented)
    a3 = engine.evaluate_sensor("hotspot_temp", 98.2, timestamp_s=30.0)
    assert a3 is not None
    assert a3.level == "WARNING"
    assert a3.count == 3

    # Drop below 96.0 -> clears to NORMAL
    a4 = engine.evaluate_sensor("hotspot_temp", 95.8, timestamp_s=40.0)
    assert a4 is None
    assert engine.get_sensor_level("hotspot_temp") == "NORMAL"


def test_hysteresis_critical_to_warning_transition() -> None:
    engine = RuleEngine(DEFAULT_RULES_PARAMS)
    # Cross critical (120.0)
    a1 = engine.evaluate_sensor("hotspot_temp", 121.0, timestamp_s=0.0)
    assert a1 is not None and a1.level == "CRITICAL"

    # Drop to 118.5 (above 120 - 2 = 118.0) -> stays CRITICAL
    a2 = engine.evaluate_sensor("hotspot_temp", 118.5, timestamp_s=10.0)
    assert a2 is not None and a2.level == "CRITICAL"

    # Drop to 117.5 (< 118.0, >= 96.0) -> steps down to WARNING
    a3 = engine.evaluate_sensor("hotspot_temp", 117.5, timestamp_s=20.0)
    assert a3 is not None and a3.level == "WARNING"


def test_alert_dedup_window() -> None:
    engine = RuleEngine(DEFAULT_RULES_PARAMS)
    window = DEFAULT_RULES_PARAMS.dedup_window_s

    a1 = engine.evaluate_sensor("pd_apparent_charge", 400.0, timestamp_s=100.0)
    assert a1 is not None and a1.count == 1

    # Within dedup window -> grouped
    a2 = engine.evaluate_sensor("pd_apparent_charge", 420.0, timestamp_s=100.0 + window - 1.0)
    assert a2 is a1
    assert a2.count == 2
    assert a2.value == 420.0

    # Outside dedup window -> new alert instance with count=1
    a3 = engine.evaluate_sensor("pd_apparent_charge", 450.0, timestamp_s=100.0 + window + 50.0)
    assert a3 is not None
    assert a3 is not a1
    assert a3.count == 1
    assert a3.first_seen_ts == 100.0 + window + 50.0


def test_dga_fault_classification_iec60599_style() -> None:
    # Normal background
    normal = classify_dga_fault({"h2": 20, "ch4": 15, "c2h2": 0.2, "c2h4": 10, "c2h6": 10, "co": 100})
    assert normal.fault_type == "NORMAL"
    assert normal.reason_code == "DGA_NORMAL"

    # PD: high H2, low CH4/H2 (<0.1), low C2H2/C2H4 (<0.1), low C2H4/C2H6 (<0.2)
    pd = classify_dga_fault({"h2": 500, "ch4": 20, "c2h2": 0.1, "c2h4": 5, "c2h6": 50})
    assert pd.fault_type == "PD"
    assert pd.reason_code == "DGA_FAULT_PD"

    # D2: high energy discharge (C2H2/C2H4 >= 0.6, C2H4/C2H6 > 1.0)
    d2 = classify_dga_fault({"h2": 200, "ch4": 100, "c2h2": 150, "c2h4": 180, "c2h6": 30})
    assert d2.fault_type == "D2"
    assert d2.reason_code == "DGA_FAULT_D2"

    # T3: thermal > 700 C (C2H2/C2H4 < 0.1, CH4/H2 > 1.0, C2H4/C2H6 > 4.0)
    t3 = classify_dga_fault({"h2": 50, "ch4": 200, "c2h2": 1.0, "c2h4": 300, "c2h6": 50})
    assert t3.fault_type == "T3"
    assert t3.reason_code == "DGA_FAULT_T3"


def test_evaluate_all_structured_alert_fields() -> None:
    engine = RuleEngine(DEFAULT_RULES_PARAMS)
    alerts = engine.evaluate_all(
        readings={"hotspot_temp": 125.0, "top_oil_temp": 70.0},
        timestamp_s=1000.0,
        dga={"h2": 200.0, "ch4": 100.0, "c2h2": 40.0, "c2h4": 50.0, "c2h6": 20.0, "co": 200.0},
    )
    assert len(alerts) >= 2
    hs_alert = next(a for a in alerts if a.sensor == "hotspot_temp")
    assert hs_alert.part == "winding_hv"
    assert hs_alert.level == "CRITICAL"
    assert hs_alert.value == 125.0
    assert hs_alert.threshold == DEFAULT_RULES_PARAMS.thresholds["hotspot_temp"].critical
    assert hs_alert.reason_code == "WINDING_HV_HOTSPOT_TEMP_CRITICAL"
    assert hs_alert.unit == "degC"
