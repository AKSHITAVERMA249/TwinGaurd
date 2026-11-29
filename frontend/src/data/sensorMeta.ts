export interface SensorMeta {
  name: string;
  unit: string;
  warning?: number;
  critical?: number;
}

export const SENSOR_META: Record<string, SensorMeta> = {
  ambient_temp: { name: "Ambient Temperature", unit: "°C", warning: 45, critical: 50 },
  load_pu: { name: "Per-Unit Load (K)", unit: "p.u.", warning: 1.0, critical: 1.2 },
  ground_current: { name: "Core/Tank Ground Current", unit: "A", warning: 0.5, critical: 2.0 },
  top_oil_temp: { name: "Top-Oil Temperature", unit: "°C", warning: 85, critical: 105 },
  core_temp: { name: "Core Temperature", unit: "°C", warning: 95, critical: 115 },
  hotspot_temp: { name: "HV Winding Hot-Spot", unit: "°C", warning: 98, critical: 120 },
  ageing_rate: { name: "Relative Ageing Rate (V)", unit: "p.u.", warning: 4.0, critical: 16.0 },
  loss_of_life_hours: { name: "Cumulative Loss of Life", unit: "h" },
  winding_lv_temp: { name: "LV Winding Temperature", unit: "°C", warning: 92, critical: 115 },
  pd_apparent_charge: { name: "Partial Discharge", unit: "pC", warning: 300, critical: 1000 },
  bushing_hv_1_tan_delta: { name: "HV Bushing A Tan Delta", unit: "%", warning: 0.7, critical: 1.0 },
  bushing_hv_2_tan_delta: { name: "HV Bushing B Tan Delta", unit: "%", warning: 0.7, critical: 1.0 },
  bushing_hv_3_tan_delta: { name: "HV Bushing C Tan Delta", unit: "%", warning: 0.7, critical: 1.0 },
  bushing_lv_1_tan_delta: { name: "LV Bushing a Tan Delta", unit: "%", warning: 0.7, critical: 1.0 },
  bushing_lv_2_tan_delta: { name: "LV Bushing b Tan Delta", unit: "%", warning: 0.7, critical: 1.0 },
  bushing_lv_3_tan_delta: { name: "LV Bushing c Tan Delta", unit: "%", warning: 0.7, critical: 1.0 },
  radiator_inlet_temp: { name: "Radiator Inlet Oil Temp", unit: "°C", warning: 85, critical: 105 },
  radiator_outlet_temp: { name: "Radiator Outlet Oil Temp", unit: "°C", warning: 75, critical: 95 },
  fan_stage: { name: "Cooling Fan Stage", unit: "stage" },
  conservator_oil_level: { name: "Conservator Oil Level", unit: "%", warning: 85, critical: 95 },
  tdcg: { name: "Total Diss. Combustible Gas", unit: "ppm", warning: 720, critical: 1920 },
  h2: { name: "Hydrogen (H2)", unit: "ppm", warning: 100, critical: 700 },
  ch4: { name: "Methane (CH4)", unit: "ppm", warning: 120, critical: 400 },
  c2h2: { name: "Acetylene (C2H2)", unit: "ppm", warning: 2, critical: 35 },
  c2h4: { name: "Ethylene (C2H4)", unit: "ppm", warning: 50, critical: 200 },
  c2h6: { name: "Ethane (C2H6)", unit: "ppm", warning: 65, critical: 150 },
  co: { name: "Carbon Monoxide (CO)", unit: "ppm", warning: 350, critical: 1000 },
  co2: { name: "Carbon Dioxide (CO2)", unit: "ppm", warning: 2500, critical: 10000 },
  buchholz_gas: { name: "Buchholz Accumulated Gas", unit: "mL", warning: 50, critical: 200 },
  oltc_tap: { name: "OLTC Tap Position", unit: "tap" },
  oltc_motor_current: { name: "OLTC Drive Motor Current", unit: "A", warning: 6.0, critical: 9.0 },
};

/** Primary sensor shown on 3D callout tags for each monitored part. */
export const PRIMARY_PART_SENSOR: Record<string, string> = {
  site: "load_pu",
  tank: "top_oil_temp",
  core: "core_temp",
  winding_hv: "hotspot_temp",
  winding_lv: "winding_lv_temp",
  bushing_hv_1: "pd_apparent_charge",
  bushing_hv_2: "bushing_hv_2_tan_delta",
  bushing_hv_3: "bushing_hv_3_tan_delta",
  bushing_lv_1: "bushing_lv_1_tan_delta",
  bushing_lv_2: "bushing_lv_2_tan_delta",
  bushing_lv_3: "bushing_lv_3_tan_delta",
  radiator_bank: "radiator_inlet_temp",
  fans: "fan_stage",
  conservator: "tdcg",
  buchholz: "buchholz_gas",
  oltc: "oltc_tap",
};
