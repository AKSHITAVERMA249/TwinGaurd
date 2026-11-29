import type { AlertItem, PartState, PartStatus } from "../types/twin";
import type { TwinProvider, TwinProviderCallbacks } from "./liveProvider";
import { PRIMARY_PART_SENSOR, SENSOR_META } from "./sensorMeta";

export class MockProvider implements TwinProvider {
  private timer: number | null = null;
  private tick = 0;
  private forced: Record<string, PartStatus> = {};
  private callbacks: TwinProviderCallbacks | null = null;
  private lolHours = 0.42;

  start(callbacks: TwinProviderCallbacks): void {
    this.callbacks = callbacks;
    callbacks.onConnectionChange?.("LIVE STREAM");
    this.emit();
    this.timer = window.setInterval(() => this.emit(), 2000);
  }

  stop(): void {
    if (this.timer !== null) {
      window.clearInterval(this.timer);
      this.timer = null;
    }
    this.callbacks?.onConnectionChange?.("DISCONNECTED");
    this.callbacks = null;
  }

  forcePartStatus(partId: string, status: PartStatus | null): void {
    if (status === null) {
      delete this.forced[partId];
    } else {
      this.forced[partId] = status;
    }
    this.emit();
  }

  private noise(amp: number, phaseOffset: number): number {
    return Math.sin(this.tick * 0.43 + phaseOffset) * amp * 0.65 +
      Math.cos(this.tick * 1.17 + phaseOffset * 2.1) * amp * 0.35;
  }

  private emit(): void {
    if (!this.callbacks) return;
    this.tick += 1;
    const ts = this.tick * 300;
    const wave = Math.sin(this.tick * 0.15);

    const ambient = 26.4 + 2.2 * wave + this.noise(0.3, 0.2);
    const load = 0.72 + 0.14 * wave + this.noise(0.02, 0.5);
    const topOil = ambient + 31.0 * Math.pow(load, 1.4) + this.noise(0.4, 1.1);
    const hotspot = topOil + 14.5 * Math.pow(load, 1.3) + this.noise(0.5, 1.4);
    const ageing = Math.pow(2, (hotspot - 98) / 6);
    this.lolHours += ageing * (300 / 3600);

    const pdVal = Math.max(12, 48 + 14 * load + this.noise(8, 2.0));
    const tdBase = 0.34 + 0.02 * load + this.noise(0.01, 2.4);
    const h2 = 24 + this.noise(2.5, 3.1);
    const ch4 = 19 + this.noise(1.8, 3.5);
    const c2h2 = 0.35 + Math.abs(this.noise(0.1, 3.9));
    const c2h4 = 13 + this.noise(1.2, 4.1);
    const c2h6 = 15 + this.noise(1.0, 4.4);
    const co = 148 + this.noise(8, 4.8);
    const co2 = 1140 + this.noise(30, 5.1);
    const tdcg = h2 + ch4 + c2h2 + c2h4 + c2h6 + co;
    const fanStage = topOil < 65 ? 0 : topOil < 80 ? 1 : 2;

    const parts: Record<string, PartState> = {
      site: {
        status: "NORMAL",
        readings: {
          ambient_temp: { value: +ambient.toFixed(2), unit: "°C", quality: "SIMULATED" },
          load_pu: { value: +load.toFixed(3), unit: "p.u.", quality: "SIMULATED" },
          ground_current: { value: +(0.11 + this.noise(0.02, 0.9)).toFixed(3), unit: "A", quality: "SIMULATED" },
        },
      },
      tank: {
        status: "NORMAL",
        readings: {
          top_oil_temp: {
            value: +topOil.toFixed(2),
            unit: "°C",
            quality: "COMPUTED",
            quality_detail: "COMPUTED (from SIMULATED)",
          },
        },
      },
      core: {
        status: "NORMAL",
        readings: {
          core_temp: { value: +(topOil + 7.2 + this.noise(0.4, 1.7)).toFixed(2), unit: "°C", quality: "SIMULATED" },
        },
      },
      winding_hv: {
        status: "NORMAL",
        readings: {
          hotspot_temp: {
            value: +hotspot.toFixed(2),
            unit: "°C",
            quality: "COMPUTED",
            quality_detail: "COMPUTED (from SIMULATED)",
          },
          ageing_rate: {
            value: +ageing.toFixed(4),
            unit: "p.u.",
            quality: "COMPUTED",
            quality_detail: "COMPUTED (from SIMULATED)",
          },
          loss_of_life_hours: {
            value: +this.lolHours.toFixed(3),
            unit: "h",
            quality: "COMPUTED",
            quality_detail: "COMPUTED (from SIMULATED)",
          },
        },
      },
      winding_lv: {
        status: "NORMAL",
        readings: {
          winding_lv_temp: { value: +(hotspot - 4.2 + this.noise(0.3, 1.9)).toFixed(2), unit: "°C", quality: "SIMULATED" },
        },
      },
      bushing_hv_1: {
        status: "NORMAL",
        readings: {
          pd_apparent_charge: { value: +pdVal.toFixed(1), unit: "pC", quality: "SIMULATED" },
          bushing_hv_1_tan_delta: { value: +tdBase.toFixed(3), unit: "%", quality: "SIMULATED" },
        },
      },
      bushing_hv_2: {
        status: "NORMAL",
        readings: {
          bushing_hv_2_tan_delta: { value: +(tdBase + 0.01).toFixed(3), unit: "%", quality: "SIMULATED" },
        },
      },
      bushing_hv_3: {
        status: "NORMAL",
        readings: {
          bushing_hv_3_tan_delta: { value: +(tdBase - 0.01).toFixed(3), unit: "%", quality: "SIMULATED" },
        },
      },
      bushing_lv_1: {
        status: "NORMAL",
        readings: {
          bushing_lv_1_tan_delta: { value: +(tdBase * 0.9).toFixed(3), unit: "%", quality: "SIMULATED" },
        },
      },
      bushing_lv_2: {
        status: "NORMAL",
        readings: {
          bushing_lv_2_tan_delta: { value: +(tdBase * 0.91).toFixed(3), unit: "%", quality: "SIMULATED" },
        },
      },
      bushing_lv_3: {
        status: "NORMAL",
        readings: {
          bushing_lv_3_tan_delta: { value: +(tdBase * 0.89).toFixed(3), unit: "%", quality: "SIMULATED" },
        },
      },
      radiator_bank: {
        status: "NORMAL",
        readings: {
          radiator_inlet_temp: { value: +(topOil - 1.4).toFixed(2), unit: "°C", quality: "SIMULATED" },
          radiator_outlet_temp: { value: +(topOil - 12.2 - 3 * fanStage).toFixed(2), unit: "°C", quality: "SIMULATED" },
        },
      },
      fans: {
        status: "NORMAL",
        readings: {
          fan_stage: { value: fanStage, unit: "stage", quality: "SIMULATED" },
        },
      },
      conservator: {
        status: "NORMAL",
        readings: {
          conservator_oil_level: { value: +(54 + 0.3 * (topOil - 40)).toFixed(1), unit: "%", quality: "SIMULATED" },
          tdcg: { value: +tdcg.toFixed(1), unit: "ppm", quality: "SIMULATED" },
          h2: { value: +h2.toFixed(1), unit: "ppm", quality: "SIMULATED" },
          ch4: { value: +ch4.toFixed(1), unit: "ppm", quality: "SIMULATED" },
          c2h2: { value: +c2h2.toFixed(2), unit: "ppm", quality: "SIMULATED" },
          c2h4: { value: +c2h4.toFixed(1), unit: "ppm", quality: "SIMULATED" },
          c2h6: { value: +c2h6.toFixed(1), unit: "ppm", quality: "SIMULATED" },
          co: { value: +co.toFixed(1), unit: "ppm", quality: "SIMULATED" },
          co2: { value: +co2.toFixed(1), unit: "ppm", quality: "SIMULATED" },
        },
      },
      buchholz: {
        status: "NORMAL",
        readings: {
          buchholz_gas: { value: 2.0, unit: "mL", quality: "SIMULATED" },
        },
      },
      oltc: {
        status: "NORMAL",
        readings: {
          oltc_tap: { value: Math.round((load - 0.7) * 5), unit: "tap", quality: "SIMULATED" },
          oltc_motor_current: { value: +(0.24 + this.noise(0.03, 5.5)).toFixed(2), unit: "A", quality: "SIMULATED" },
        },
      },
    };

    const alertsActive: AlertItem[] = [];
    let thermalSub = 96.4;
    let dgaSub = 98.5;
    let pdSub = 97.8;

    for (const [partId, forcedStatus] of Object.entries(this.forced)) {
      const part = parts[partId];
      if (!part) continue;
      part.status = forcedStatus;
      const primaryKey = PRIMARY_PART_SENSOR[partId];
      const meta = primaryKey ? SENSOR_META[primaryKey] : undefined;
      if (primaryKey && part.readings[primaryKey] && meta) {
        const thr = forcedStatus === "CRITICAL" ? (meta.critical ?? 100) : (meta.warning ?? 80);
        const bumped = +(thr * 1.12).toFixed(2);
        part.readings[primaryKey] = {
          ...part.readings[primaryKey],
          value: bumped,
        };
        if (forcedStatus === "WARNING" || forcedStatus === "CRITICAL") {
          alertsActive.push({
            part: partId,
            sensor: primaryKey,
            level: forcedStatus,
            value: bumped,
            threshold: thr,
            reason_code: `${partId.toUpperCase()}_${primaryKey.toUpperCase()}_${forcedStatus}`,
            unit: meta.unit,
            count: 1,
            first_seen_ts: ts,
            last_seen_ts: ts,
          });
        }
      }
      if (forcedStatus === "CRITICAL") {
        if (partId.includes("winding") || partId === "tank" || partId === "radiator_bank") thermalSub = 22.0;
        else if (partId === "conservator" || partId === "buchholz") dgaSub = 18.0;
        else pdSub = 15.0;
      } else if (forcedStatus === "WARNING") {
        if (partId.includes("winding") || partId === "tank" || partId === "radiator_bank") thermalSub = 58.0;
        else if (partId === "conservator" || partId === "buchholz") dgaSub = 55.0;
        else pdSub = 56.0;
      }
    }

    const score = +(0.45 * thermalSub + 0.35 * dgaSub + 0.2 * pdSub).toFixed(1);

    this.callbacks.onMessage({
      ts,
      mode: "simulation",
      mode_reason: "Mock stream (Phase 3 preview)",
      asset_id: "tx-33-11-01",
      active_scenarios: Object.keys(this.forced).length ? ["dev_override"] : [],
      replay_mae_degc: null,
      health: {
        score,
        factors: [
          { factor: "thermal", sub_score: thermalSub, weight: 0.45, reduction: +(0.45 * (100 - thermalSub)).toFixed(2) },
          { factor: "dga", sub_score: dgaSub, weight: 0.35, reduction: +(0.35 * (100 - dgaSub)).toFixed(2) },
          { factor: "pd", sub_score: pdSub, weight: 0.2, reduction: +(0.2 * (100 - pdSub)).toFixed(2) },
        ],
      },
      parts,
      alerts_new: alertsActive,
      alerts_active: alertsActive,
    });
  }
}
