"""Asset configuration for the 33/11 kV ONAN power transformer (tx-33-11-01)."""

from __future__ import annotations

from backend.config.transformer_params import DEFAULT_RULES_PARAMS
from backend.registry import (
    AssetConfig,
    AssetRegistry,
    PartConfig,
    ScenarioConfig,
    SensorConfig,
)

TRANSFORMER_ASSET_ID = "tx-33-11-01"


def build_transformer_asset() -> AssetConfig:
    """Build the config-driven 33/11 kV ONAN transformer asset."""
    t = DEFAULT_RULES_PARAMS.thresholds

    parts = [
        PartConfig("site", "Substation Site", "Substation bay, ambient weather, and ground grid"),
        PartConfig("tank", "Main Tank", "Oil-filled main steel tank", parent_id="site"),
        PartConfig("core", "Magnetic Core", "Laminated silicon-steel core", parent_id="tank"),
        PartConfig("winding_hv", "HV Winding (33 kV)", "Primary high-voltage winding", parent_id="tank"),
        PartConfig("winding_lv", "LV Winding (11 kV)", "Secondary low-voltage winding", parent_id="tank"),
        PartConfig("bushing_hv_1", "HV Bushing Phase A", "33 kV condenser bushing R/A", parent_id="tank"),
        PartConfig("bushing_hv_2", "HV Bushing Phase B", "33 kV condenser bushing Y/B", parent_id="tank"),
        PartConfig("bushing_hv_3", "HV Bushing Phase C", "33 kV condenser bushing B/C", parent_id="tank"),
        PartConfig("bushing_lv_1", "LV Bushing Phase a", "11 kV porcelain bushing a", parent_id="tank"),
        PartConfig("bushing_lv_2", "LV Bushing Phase b", "11 kV porcelain bushing b", parent_id="tank"),
        PartConfig("bushing_lv_3", "LV Bushing Phase c", "11 kV porcelain bushing c", parent_id="tank"),
        PartConfig("radiator_bank", "Radiator Bank", "External ONAN cooling radiator fins", parent_id="tank"),
        PartConfig("fans", "Cooling Fans", "Auxiliary staged cooling fans", parent_id="radiator_bank"),
        PartConfig("conservator", "Conservator Tank", "Oil expansion tank and DGA sampling point", parent_id="tank"),
        PartConfig("buchholz", "Buchholz Relay", "Gas-actuated protection relay", parent_id="conservator"),
        PartConfig("oltc", "On-Load Tap Changer", "33 kV diverter & selector switch", parent_id="tank"),
    ]

    sensors = [
        # Site & Load
        SensorConfig("ambient_temp", "site", "Ambient Temperature", "degC", "live", warning=45.0, critical=50.0, hysteresis=1.0, source_note="TODO-VERIFY: IEC 60076-1 ambient max 40/50 degC"),
        SensorConfig("load_pu", "site", "Per-Unit Load (K)", "p.u.", "live", warning=1.0, critical=1.2, hysteresis=0.05, source_note="TODO-VERIFY: IEC 60076-7 loading guide"),
        SensorConfig("ground_current", "site", "Core/Tank Ground Current", "A", "simulated", warning=0.5, critical=2.0, hysteresis=0.05, source_note="TODO-VERIFY: IEEE C57.143 / utility core ground current limit"),
        # Tank & Core
        SensorConfig("top_oil_temp", "tank", "Top-Oil Temperature", "degC", "computed", warning=t["top_oil_temp"].warning, critical=t["top_oil_temp"].critical, hysteresis=t["top_oil_temp"].hysteresis, source_note=t["top_oil_temp"].source),
        SensorConfig("core_temp", "core", "Core Temperature", "degC", "simulated", warning=95.0, critical=115.0, hysteresis=2.0, source_note="TODO-VERIFY: IEC 60076-7 core surface limit"),
        # Windings
        SensorConfig("hotspot_temp", "winding_hv", "HV Winding Hot-Spot", "degC", "computed", warning=t["hotspot_temp"].warning, critical=t["hotspot_temp"].critical, hysteresis=t["hotspot_temp"].hysteresis, source_note=t["hotspot_temp"].source),
        SensorConfig("ageing_rate", "winding_hv", "Relative Ageing Rate (V)", "p.u.", "computed", warning=t["ageing_rate"].warning, critical=t["ageing_rate"].critical, hysteresis=t["ageing_rate"].hysteresis, source_note=t["ageing_rate"].source),
        SensorConfig("loss_of_life_hours", "winding_hv", "Cumulative Loss of Life", "h", "computed", source_note="IEC 60076-7 Clause 6.2 integral of V"),
        SensorConfig("winding_lv_temp", "winding_lv", "LV Winding Temperature", "degC", "simulated", warning=92.0, critical=115.0, hysteresis=2.0, source_note="TODO-VERIFY: IEC 60076-7"),
        # Bushings
        SensorConfig("pd_apparent_charge", "bushing_hv_1", "Partial Discharge", "pC", "simulated", warning=t["pd_apparent_charge"].warning, critical=t["pd_apparent_charge"].critical, hysteresis=t["pd_apparent_charge"].hysteresis, source_note=t["pd_apparent_charge"].source),
        SensorConfig("bushing_hv_1_tan_delta", "bushing_hv_1", "HV Bushing A Tan Delta", "%", "simulated", warning=0.7, critical=1.0, hysteresis=0.05, source_note="TODO-VERIFY: IEC 60137 / IEEE C57.19.01"),
        SensorConfig("bushing_hv_2_tan_delta", "bushing_hv_2", "HV Bushing B Tan Delta", "%", "simulated", warning=0.7, critical=1.0, hysteresis=0.05, source_note="TODO-VERIFY: IEC 60137 / IEEE C57.19.01"),
        SensorConfig("bushing_hv_3_tan_delta", "bushing_hv_3", "HV Bushing C Tan Delta", "%", "simulated", warning=0.7, critical=1.0, hysteresis=0.05, source_note="TODO-VERIFY: IEC 60137 / IEEE C57.19.01"),
        SensorConfig("bushing_lv_1_tan_delta", "bushing_lv_1", "LV Bushing a Tan Delta", "%", "simulated", warning=0.7, critical=1.0, hysteresis=0.05, source_note="TODO-VERIFY: IEC 60137 / IEEE C57.19.01"),
        SensorConfig("bushing_lv_2_tan_delta", "bushing_lv_2", "LV Bushing b Tan Delta", "%", "simulated", warning=0.7, critical=1.0, hysteresis=0.05, source_note="TODO-VERIFY: IEC 60137 / IEEE C57.19.01"),
        SensorConfig("bushing_lv_3_tan_delta", "bushing_lv_3", "LV Bushing c Tan Delta", "%", "simulated", warning=0.7, critical=1.0, hysteresis=0.05, source_note="TODO-VERIFY: IEC 60137 / IEEE C57.19.01"),
        # Radiators & Fans
        SensorConfig("radiator_inlet_temp", "radiator_bank", "Radiator Inlet Oil Temp", "degC", "simulated", warning=85.0, critical=105.0, hysteresis=2.0, source_note="TODO-VERIFY: IEC 60076-7"),
        SensorConfig("radiator_outlet_temp", "radiator_bank", "Radiator Outlet Oil Temp", "degC", "simulated", warning=75.0, critical=95.0, hysteresis=2.0, source_note="TODO-VERIFY: IEC 60076-7"),
        SensorConfig("fan_stage", "fans", "Cooling Fan Stage", "stage", "simulated", source_note="Staged by top-oil temperature"),
        # Conservator & DGA
        SensorConfig("conservator_oil_level", "conservator", "Conservator Oil Level", "%", "simulated", warning=85.0, critical=95.0, hysteresis=2.0, source_note="TODO-VERIFY: Manufacturer OLI dial limits"),
        SensorConfig("tdcg", "conservator", "Total Diss. Combustible Gas", "ppm", "simulated", warning=t["tdcg"].warning, critical=t["tdcg"].critical, hysteresis=t["tdcg"].hysteresis, source_note=t["tdcg"].source),
        SensorConfig("h2", "conservator", "Hydrogen (H2)", "ppm", "simulated", warning=t["h2"].warning, critical=t["h2"].critical, hysteresis=t["h2"].hysteresis, source_note=t["h2"].source),
        SensorConfig("ch4", "conservator", "Methane (CH4)", "ppm", "simulated", warning=120.0, critical=400.0, hysteresis=10.0, source_note="TODO-VERIFY: IEEE C57.104-2019 Table 1"),
        SensorConfig("c2h2", "conservator", "Acetylene (C2H2)", "ppm", "simulated", warning=t["c2h2"].warning, critical=t["c2h2"].critical, hysteresis=t["c2h2"].hysteresis, source_note=t["c2h2"].source),
        SensorConfig("c2h4", "conservator", "Ethylene (C2H4)", "ppm", "simulated", warning=50.0, critical=200.0, hysteresis=5.0, source_note="TODO-VERIFY: IEEE C57.104-2019 Table 1"),
        SensorConfig("c2h6", "conservator", "Ethane (C2H6)", "ppm", "simulated", warning=65.0, critical=150.0, hysteresis=5.0, source_note="TODO-VERIFY: IEEE C57.104-2019 Table 1"),
        SensorConfig("co", "conservator", "Carbon Monoxide (CO)", "ppm", "simulated", warning=350.0, critical=1000.0, hysteresis=20.0, source_note="TODO-VERIFY: IEEE C57.104-2019 Table 1"),
        SensorConfig("co2", "conservator", "Carbon Dioxide (CO2)", "ppm", "simulated", warning=2500.0, critical=10000.0, hysteresis=100.0, source_note="TODO-VERIFY: IEEE C57.104-2019 Table 1"),
        # Buchholz
        SensorConfig("buchholz_gas", "buchholz", "Buchholz Accumulated Gas", "mL", "simulated", warning=50.0, critical=200.0, hysteresis=5.0, source_note="TODO-VERIFY: IEC 60076-22 / Buchholz relay alarm volume"),
        # OLTC
        SensorConfig("oltc_tap", "oltc", "OLTC Tap Position", "tap", "simulated", source_note="Tap range -8..+8"),
        SensorConfig("oltc_motor_current", "oltc", "OLTC Drive Motor Current", "A", "simulated", warning=6.0, critical=9.0, hysteresis=0.3, source_note="TODO-VERIFY: OLTC drive motor nameplate"),
    ]

    scenarios = [
        ScenarioConfig("overheat", "Cooling Failure / Overheat", "Radiator cooling efficiency drop causing top-oil and hot-spot rise", ["radiator_bank", "tank", "winding_hv", "fans"], ["top_oil_temp", "hotspot_temp", "radiator_outlet_temp"]),
        ScenarioConfig("overload", "Sustained Overload", "Load ramps above 1.25 p.u., accelerating thermal ageing", ["site", "tank", "winding_hv", "winding_lv"], ["load_pu", "top_oil_temp", "hotspot_temp", "ageing_rate"]),
        ScenarioConfig("gas_spike", "Thermal Fault Gas Spike", "Elevated CH4/C2H4/C2H6 indicating thermal fault (T2/T3) and Buchholz gas", ["conservator", "buchholz"], ["ch4", "c2h4", "c2h6", "tdcg", "buchholz_gas"]),
        ScenarioConfig("arcing", "High-Energy Arcing", "Sharp C2H2 + H2 rise with severe HV bushing PD burst", ["conservator", "buchholz", "bushing_hv_1"], ["c2h2", "h2", "tdcg", "pd_apparent_charge", "buchholz_gas"]),
        ScenarioConfig("pd_burst", "Partial Discharge Burst", "Elevated partial discharge apparent charge on HV bushing Phase A", ["bushing_hv_1"], ["pd_apparent_charge"]),
        ScenarioConfig("bushing_degradation", "Bushing Insulation Degradation", "Rising tan-delta and moderate PD on HV bushing Phase A", ["bushing_hv_1"], ["bushing_hv_1_tan_delta", "pd_apparent_charge"]),
        ScenarioConfig("reset", "Reset Faults", "Clear all active fault scenarios and ramp back to baseline", [], []),
    ]

    return AssetConfig(
        id=TRANSFORMER_ASSET_ID,
        name="33/11 kV Power Transformer (ONAN)",
        asset_type="power_transformer",
        status="active",
        parts=parts,
        sensors=sensors,
        scenarios=scenarios,
    )


def build_default_registry() -> AssetRegistry:
    """Create the default registry with the active 33/11 kV transformer and coming-soon generator."""
    registry = AssetRegistry()
    registry.register(build_transformer_asset())
    registry.register(
        AssetConfig(
            id="gen-sync-01",
            name="Synchronous Generator (Coming Soon)",
            asset_type="generator",
            status="coming_soon",
        )
    )
    return registry
