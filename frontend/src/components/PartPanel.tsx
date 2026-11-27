import { useMemo, useState } from "react";
import { SENSOR_META } from "../data/sensorMeta";
import { useTwinStream } from "../store/useTwinStream";
import type { HistoryPoint, PartMapEntry } from "../types/twin";
import { ExplainBox } from "./ExplainBox";

const ALERT_PART_ALIAS: Record<string, string> = {
  bushing_hv: "bushing_hv_1",
  oil_conservator: "conservator",
  winding: "winding_hv",
};

function resolveAlertPartId(part: string): string {
  return ALERT_PART_ALIAS[part] ?? part;
}

interface PartPanelProps {
  partMapEntries: PartMapEntry[];
}

function MiniTrend({
  points,
  scrubTs,
  isHistorical,
}: {
  points: HistoryPoint[];
  scrubTs: number | null;
  isHistorical: boolean;
}) {
  if (points.length < 2) {
    return <svg className="tg-sparkline" viewBox="0 0 200 22" />;
  }
  const vals = points.map((p) => p.value);
  const min = Math.min(...vals);
  const max = Math.max(...vals);
  const span = max - min || 1;
  const coords = points
    .map((p, idx) => {
      const x = (idx / (points.length - 1)) * 200;
      const y = 19 - ((p.value - min) / span) * 16;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");

  let cursorX: number | null = null;
  if (isHistorical && scrubTs !== null) {
    const t0 = points[0].ts;
    const t1 = points[points.length - 1].ts;
    if (t1 > t0 && scrubTs >= t0 && scrubTs <= t1) {
      cursorX = ((scrubTs - t0) / (t1 - t0)) * 200;
    }
  }

  return (
    <svg className="tg-sparkline" viewBox="0 0 200 22" preserveAspectRatio="none">
      <polyline fill="none" stroke="#94a3b8" strokeWidth="1.25" points={coords} />
      {cursorX !== null && (
        <line
          x1={cursorX}
          y1={0}
          x2={cursorX}
          y2={22}
          stroke="#eab308"
          strokeWidth="1.5"
        />
      )}
    </svg>
  );
}

export function PartPanel({ partMapEntries }: PartPanelProps) {
  const {
    displayMessage,
    message,
    history,
    selectedPartId,
    isStale,
    isHistorical,
    scrubTs,
    rightTab,
    persistedAlerts,
    setRightTab,
    setSelectedPart,
    scrubTo,
  } = useTwinStream();

  const [levelFilter, setLevelFilter] = useState<"ALL" | "WARNING" | "CRITICAL">("ALL");
  const [partFilter, setPartFilter] = useState<string>("ALL");
  const [statusFilter, setStatusFilter] = useState<"ALL" | "ACTIVE" | "CLEARED">("ALL");

  const activeAlerts = displayMessage?.alerts_active ?? [];
  const newAlertKeys = new Set(
    (displayMessage?.alerts_new ?? []).map((a) => `${a.part}:${a.sensor}:${a.level}`)
  );

  const liveActiveKeys = useMemo(
    () =>
      new Set(
        (message?.alerts_active ?? []).map((a) => `${a.part}:${a.sensor}:${a.level}`)
      ),
    [message]
  );

  // Deduplicate persisted alerts by (part, sensor, level, first_seen_ts)
  const groupedAlertLog = useMemo(() => {
    const map = new Map<
      string,
      {
        part: string;
        sensor: string;
        level: "WARNING" | "CRITICAL";
        value: number;
        threshold: number;
        unit: string;
        count: number;
        first_seen_ts: number;
        last_seen_ts: number;
        active: boolean;
      }
    >();
    for (const a of persistedAlerts) {
      const k = `${a.part}:${a.sensor}:${a.level}:${a.first_seen_ts}`;
      const isActive = liveActiveKeys.has(`${a.part}:${a.sensor}:${a.level}`);
      const existing = map.get(k);
      if (!existing || a.last_seen_ts >= existing.last_seen_ts) {
        map.set(k, {
          part: a.part,
          sensor: a.sensor,
          level: a.level,
          value: a.value,
          threshold: a.threshold,
          unit: a.unit,
          count: a.count,
          first_seen_ts: a.first_seen_ts,
          last_seen_ts: a.last_seen_ts,
          active: isActive,
        });
      }
    }
    return Array.from(map.values())
      .filter((item) => {
        if (levelFilter !== "ALL" && item.level !== levelFilter) return false;
        if (partFilter !== "ALL" && item.part !== partFilter) return false;
        if (statusFilter === "ACTIVE" && !item.active) return false;
        if (statusFilter === "CLEARED" && item.active) return false;
        return true;
      })
      .sort((a, b) => b.last_seen_ts - a.last_seen_ts);
  }, [persistedAlerts, liveActiveKeys, levelFilter, partFilter, statusFilter]);

  const selectedEntry = partMapEntries.find((p) => p.id === selectedPartId && !p.decorative);
  const selectedState = selectedPartId ? displayMessage?.parts[selectedPartId] : undefined;

  return (
    <aside className="tg-right">
      <div className="tg-tabs">
        <button
          type="button"
          className={`tg-tab ${rightTab === "telemetry" ? "tg-tab--active" : ""}`}
          onClick={() => setRightTab("telemetry")}
        >
          Part Telemetry
        </button>
        <button
          type="button"
          className={`tg-tab ${rightTab === "alerts" ? "tg-tab--active" : ""}`}
          onClick={() => setRightTab("alerts")}
        >
          Alert Log ({activeAlerts.length})
        </button>
      </div>

      {rightTab === "alerts" ? (
        <div className="tg-alertlog-wrap">
          <div className="tg-alert-filters">
            <select
              aria-label="Filter alert level"
              className="tg-select"
              value={levelFilter}
              onChange={(e) => setLevelFilter(e.target.value as "ALL" | "WARNING" | "CRITICAL")}
            >
              <option value="ALL">Level: ALL</option>
              <option value="CRITICAL">CRITICAL</option>
              <option value="WARNING">WARNING</option>
            </select>
            <select
              aria-label="Filter alert part"
              className="tg-select"
              value={partFilter}
              onChange={(e) => setPartFilter(e.target.value)}
            >
              <option value="ALL">Part: ALL</option>
              {partMapEntries
                .filter((p) => !p.decorative)
                .map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.id}
                  </option>
                ))}
            </select>
            <select
              aria-label="Filter alert status"
              className="tg-select"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value as "ALL" | "ACTIVE" | "CLEARED")}
            >
              <option value="ALL">State: ALL</option>
              <option value="ACTIVE">ACTIVE</option>
              <option value="CLEARED">CLEARED</option>
            </select>
          </div>

          {groupedAlertLog.length === 0 ? (
            <div style={{ padding: 10, color: "var(--text-muted)" }}>
              No matching alerts in log.
            </div>
          ) : (
            groupedAlertLog.map((a, i) => (
              <button
                key={`${a.part}-${a.sensor}-${a.first_seen_ts}-${i}`}
                type="button"
                className="tg-reading-row tg-alert-row"
                onClick={() => {
                  scrubTo(a.first_seen_ts, true);
                  setSelectedPart(resolveAlertPartId(a.part));
                }}
              >
                <div className="tg-reading-top">
                  <span className={`tg-status-badge tg-status-badge--${a.level.toLowerCase()}`}>
                    {a.level} · {a.active ? "ACTIVE" : "CLEARED"}
                  </span>
                  <span className="tg-reading-val">
                    {a.value} {a.unit}
                  </span>
                </div>
                <div className="tg-panel-sub" style={{ marginTop: 4 }}>
                  {a.part} · {a.sensor} (thr {a.threshold}) · x{a.count}
                </div>
                <div className="tg-panel-sub">
                  first {a.first_seen_ts}s · last {a.last_seen_ts}s (click to jump)
                </div>
              </button>
            ))
          )}
        </div>
      ) : (
        <>
          {!selectedEntry || !selectedState ? (
            <>
              <div className="tg-panel-header">
                <div>
                  <div className="tg-panel-title">33/11 kV Power Transformer</div>
                  <div className="tg-panel-sub">Select a 3D part or tree row to inspect</div>
                </div>
              </div>
            </>
          ) : (
            <>
              <div className="tg-panel-header">
                <div>
                  <div className="tg-panel-title">{selectedEntry.label}</div>
                  <div className="tg-panel-sub">ID: {selectedEntry.id}</div>
                </div>
                <span className={`tg-status-badge tg-status-badge--${selectedState.status.toLowerCase()}`}>
                  {selectedState.status}
                </span>
              </div>

              <div className={isStale && !isHistorical ? "tg-stale" : ""}>
                {Object.entries(selectedState.readings).map(([sensorId, reading]) => {
                  const meta = SENSOR_META[sensorId];
                  const pts = history[sensorId] ?? [];
                  return (
                    <div key={sensorId} className="tg-reading-row">
                      <div className="tg-reading-top">
                        <span className="tg-reading-name">{meta?.name ?? sensorId}</span>
                        <span className="tg-reading-val">
                          {reading.value} {reading.unit}
                        </span>
                      </div>
                      <div className="tg-reading-meta">
                        <span
                          className="tg-quality"
                          title={reading.quality_detail ?? reading.quality}
                        >
                          {isStale && !isHistorical ? "STALE" : reading.quality}
                        </span>
                        <span className="tg-thresholds">
                          {meta?.warning !== undefined ? `WARN ${meta.warning}` : "WARN —"} ·{" "}
                          {meta?.critical !== undefined ? `CRIT ${meta.critical}` : "CRIT —"}
                        </span>
                      </div>
                      <MiniTrend points={pts} scrubTs={scrubTs} isHistorical={isHistorical} />
                    </div>
                  );
                })}
              </div>
            </>
          )}

          <div className="tg-section-head">Active Alerts ({activeAlerts.length})</div>
          {activeAlerts.length === 0 ? (
            <div style={{ padding: 10, color: "var(--text-muted)" }}>
              No active threshold alerts.
            </div>
          ) : (
            activeAlerts.map((a, i) => {
              const isNew = newAlertKeys.has(`${a.part}:${a.sensor}:${a.level}`);
              return (
                <button
                  key={`${a.part}-${a.sensor}-${a.level}-${i}`}
                  type="button"
                  className={`tg-reading-row tg-alert-row ${isNew ? "tg-alert--new" : ""}`}
                  onClick={() => setSelectedPart(resolveAlertPartId(a.part))}
                >
                  <div className="tg-reading-top">
                    <span className={`tg-status-badge tg-status-badge--${a.level.toLowerCase()}`}>
                      {a.level}
                    </span>
                    <span className="tg-reading-val">
                      {a.value} {a.unit}
                    </span>
                  </div>
                  <div className="tg-panel-sub" style={{ marginTop: 4 }}>
                    {a.part} · {a.sensor} (thr {a.threshold} {a.unit}) · x{a.count} · since {a.first_seen_ts}s
                  </div>
                </button>
              );
            })
          )}

          <ExplainBox partId={selectedEntry ? selectedEntry.id : "overall"} />
        </>
      )}
    </aside>
  );
}
