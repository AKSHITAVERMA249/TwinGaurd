export type QualityTag = "LIVE" | "REPLAY" | "SIMULATED" | "COMPUTED";
export type PartStatus = "NORMAL" | "WARNING" | "CRITICAL";
export type DataMode = "live" | "replay" | "simulation";

export interface SensorReading {
  value: number;
  unit: string;
  quality: QualityTag;
  quality_detail?: string;
}

export interface PartState {
  status: PartStatus;
  readings: Record<string, SensorReading>;
}

export interface HealthFactor {
  factor: string;
  sub_score: number;
  weight: number;
  reduction: number;
}

export interface AlertItem {
  part: string;
  sensor: string;
  level: "WARNING" | "CRITICAL";
  value: number;
  threshold: number;
  reason_code: string;
  unit: string;
  count: number;
  first_seen_ts: number;
  last_seen_ts: number;
}

export interface TwinStreamMessage {
  ts: number;
  mode: DataMode;
  mode_reason: string;
  asset_id: string;
  active_scenarios: string[];
  replay_mae_degc: number | null;
  health: {
    score: number;
    factors: HealthFactor[];
  };
  parts: Record<string, PartState>;
  alerts_new: AlertItem[];
  alerts_active: AlertItem[];
}

export interface PartMapEntry {
  id: string;
  label: string;
  nodeName: string | null;
  procedural: boolean;
  cloneOf?: string;
  decorative?: boolean;
  monitored?: boolean;
  anchorSpace?: "tank_bbox_fraction" | string;
  anchor: [number, number, number];
  sizeFraction?: [number, number, number];
  offsetFraction?: [number, number, number];
  worldOffset?: [number, number, number];
  worldAnchor?: [number, number, number];
  signalKey: string | null;
}

export interface PartMapFile {
  schemaVersion: string;
  sourceCoordinates: string;
  parts: PartMapEntry[];
  anchorNotes?: string;
  selectionNotes?: string;
}

export interface HistoryPoint {
  ts: number;
  value: number;
}

export interface TimelineMarker {
  ts: number;
  event_type: "alert_start" | "alert_clear" | "scenario_start" | "scenario_stop" | "mode_change";
  level: "WARNING" | "CRITICAL" | null;
  part_id: string | null;
  sensor_id: string | null;
  detail: string;
}

export interface TimelineResponse {
  min_ts: number | null;
  max_ts: number | null;
  step_hint: number;
  markers: TimelineMarker[];
}

export interface PersistedAlert {
  ts: number;
  asset_id: string;
  part: string;
  sensor: string;
  level: "WARNING" | "CRITICAL";
  value: number;
  threshold: number;
  reason_code: string;
  unit: string;
  count: number;
  first_seen_ts: number;
  last_seen_ts: number;
}

export interface ExplainFactor {
  type: "health_factor" | "alert";
  factor?: string;
  sub_score?: number;
  weight?: number;
  reduction?: number;
  part?: string;
  sensor?: string;
  level?: string;
  value?: number;
  unit?: string;
  threshold?: number;
  reason_code?: string;
}

export interface ExplainAction {
  reason_code: string;
  action: string;
  urgency: string;
  source: string;
}

export interface ExplainResponse {
  part_id: string;
  status: string;
  ts: number | null;
  provenance: string;
  summary_template: string;
  summary_text: string;
  rule_based_text: string;
  contributing_factors: ExplainFactor[];
  recommended_actions: ExplainAction[];
  data_quality: string[];
}
