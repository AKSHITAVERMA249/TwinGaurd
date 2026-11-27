import { useState } from "react";
import { useTwinStream } from "../store/useTwinStream";
import type { PartMapEntry, PartStatus } from "../types/twin";
import { ExplainBox } from "./ExplainBox";

interface TopBarProps {
  partMapEntries: PartMapEntry[];
}

export function TopBar({ partMapEntries }: TopBarProps) {
  const {
    displayMessage: message,
    selectedPartId,
    cutaway,
    thermalView,
    showTags,
    autoFocusCritical,
    connectionState,
    isStale,
    lastUpdateWallMs,
    isMockMode,
    isDevMode,
    forcedStatus,
    toggleCutaway,
    toggleThermalView,
    toggleTags,
    toggleAutoFocusCritical,
    setSelectedPart,
    setShowAbout,
    forcePartStatus,
  } = useTwinStream();

  const [showHealthWhy, setShowHealthWhy] = useState(false);
  const score = message?.health.score ?? 100;
  const factors = message?.health.factors ?? [];
  const targetPart = selectedPartId ?? "winding_hv";
  const currentForced = forcedStatus[targetPart] ?? "";

  const connClass =
    connectionState === "LIVE STREAM"
      ? "tg-conn--live"
      : connectionState === "DISCONNECTED"
        ? "tg-conn--down"
        : "tg-conn--warn";

  const lastUpdateStr = lastUpdateWallMs
    ? new Date(lastUpdateWallMs).toLocaleTimeString()
    : "—";

  return (
    <header className="tg-topbar">
      <div className="tg-topbar-group">
        <span className="tg-brand">TwinGuard</span>
        <span className={`tg-conn-pill ${connClass}`}>
          {connectionState}
        </span>
        <span className="tg-mode-pill" title={message?.mode_reason ?? ""}>
          MODE: {message ? message.mode.toUpperCase() : "INIT"}
        </span>
        {isStale && (
          <span className="tg-stale-badge" title={`Last update: ${lastUpdateStr}`}>
            STALE ({lastUpdateStr})
          </span>
        )}
        <button
          type="button"
          className={`tg-btn ${thermalView ? "tg-btn--active" : ""}`}
          onClick={toggleThermalView}
          title="Visualise modelled temperatures (not measured infrared thermography)"
        >
          Thermal view: {thermalView ? "ON" : "OFF"}
        </button>
        <button
          type="button"
          className={`tg-btn ${cutaway ? "tg-btn--active" : ""}`}
          onClick={toggleCutaway}
        >
          Cutaway: {cutaway ? "ON" : "OFF"}
        </button>
        <button
          type="button"
          className={`tg-btn ${showTags ? "tg-btn--active" : ""}`}
          onClick={toggleTags}
        >
          Tags: {showTags ? "ON" : "OFF"}
        </button>
        <button
          type="button"
          className={`tg-btn ${autoFocusCritical ? "tg-btn--active" : ""}`}
          onClick={toggleAutoFocusCritical}
          title="Automatically focus camera when a new CRITICAL alert arrives"
        >
          Auto-focus CRIT: {autoFocusCritical ? "ON" : "OFF"}
        </button>
        <button
          type="button"
          className="tg-btn"
          onClick={() => setSelectedPart(null)}
        >
          Overview
        </button>
      </div>

      <div className="tg-topbar-group">
        <div className="tg-health-wrap">
          <span>HEALTH</span>
          <strong>{score.toFixed(1)} / 100</strong>
          <button
            type="button"
            className={`tg-btn tg-btn--sm ${showHealthWhy ? "tg-btn--active" : ""}`}
            onClick={() => setShowHealthWhy((v) => !v)}
          >
            Why?
          </button>
          {showHealthWhy ? (
            <div className="tg-health-popover">
              <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 6 }}>
                <strong>Why is health {score.toFixed(1)}?</strong>
                <button type="button" className="tg-btn tg-btn--sm" onClick={() => setShowHealthWhy(false)}>
                  Close
                </button>
              </div>
              <ExplainBox partId="overall" />
            </div>
          ) : (
            <div className="tg-health-tooltip">
              <div style={{ marginBottom: 4, color: "var(--text-secondary)" }}>
                Per-Factor Contributions
              </div>
              {factors.map((f) => (
                <div
                  key={f.factor}
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    padding: "2px 0",
                    borderTop: "1px solid var(--border)",
                  }}
                >
                  <span>
                    {f.factor.toUpperCase()} ({(f.weight * 100).toFixed(0)}%)
                  </span>
                  <span>
                    {f.sub_score.toFixed(1)} (-{f.reduction.toFixed(1)})
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>

        {isDevMode && isMockMode && (
          <div className="tg-dev-controls" title="Dev control (?dev=1): force part status">
            <span style={{ color: "var(--text-muted)", fontFamily: "var(--font-mono)", fontSize: 10 }}>
              DEV:
            </span>
            <select
              aria-label="Force part status"
              className="tg-select"
              value={currentForced}
              onChange={(e) => {
                const val = e.target.value as PartStatus | "";
                forcePartStatus(targetPart, val === "" ? null : val);
              }}
            >
              <option value="">{targetPart}: AUTO</option>
              <option value="NORMAL">{targetPart}: NORMAL</option>
              <option value="WARNING">{targetPart}: WARNING</option>
              <option value="CRITICAL">{targetPart}: CRITICAL</option>
            </select>
            {Object.keys(forcedStatus).length > 0 && (
              <button
                type="button"
                className="tg-btn"
                onClick={() => {
                  for (const id of partMapEntries.map((p) => p.id)) {
                    forcePartStatus(id, null);
                  }
                }}
              >
                Clear
              </button>
            )}
          </div>
        )}

        <button type="button" className="tg-btn" onClick={() => setShowAbout(true)}>
          About
        </button>
      </div>
    </header>
  );
}
