import { useState } from "react";
import { PRIMARY_PART_SENSOR } from "../data/sensorMeta";
import { useTwinStream } from "../store/useTwinStream";
import type { DataMode, PartMapEntry } from "../types/twin";

interface AssetTreeProps {
  partMapEntries: PartMapEntry[];
}

const SCENARIOS = [
  "overheat",
  "overload",
  "gas_spike",
  "arcing",
  "pd_burst",
  "bushing_degradation",
  "reset",
];

export function AssetTree({ partMapEntries }: AssetTreeProps) {
  const {
    displayMessage: message,
    selectedPartId,
    isStale,
    isMockMode,
    controlRequired,
    controlUnlocked,
    actionError,
    unlockControlKey,
    lockControl,
    setSelectedPart,
    setMode,
    triggerScenario,
  } = useTwinStream();
  const [keyInput, setKeyInput] = useState("");

  const monitoredParts = partMapEntries.filter((p) => !p.decorative);
  const currentMode = message?.mode ?? "simulation";
  const activeScenarios = new Set(message?.active_scenarios ?? []);
  const isLocked = controlRequired && !controlUnlocked;
  const scenariosEnabled = !isMockMode && !isLocked;

  const handleTriggerScenario = async (sc: string) => {
    try {
      if (currentMode !== "simulation") {
        await setMode("simulation");
      }
      await triggerScenario(sc);
    } catch {
      // actionError in store handles feedback
    }
  };

  return (
    <aside className="tg-left">
      <div className="tg-section-head">Assets</div>
      <div className="tg-asset-list">
        <div className="tg-asset-item tg-asset-item--active">
          <span>33/11 kV Transformer (ONAN)</span>
          <span className="tg-dot tg-dot--normal" />
        </div>
        <div className="tg-asset-item tg-asset-item--disabled">
          <span>11 kV Switchgear</span>
          <span>Coming soon</span>
        </div>
        <div className="tg-asset-item tg-asset-item--disabled">
          <span>Synchronous Generator</span>
          <span>Coming soon</span>
        </div>
      </div>

      <div className="tg-section-head">Simulation Controls</div>
      <div className="tg-controls-box">
        {isLocked ? (
          <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
            <div className="tg-mode-reason" style={{ whiteSpace: "normal" }}>
              Fault injection is locked. The key is in the submission email.
            </div>
            <div style={{ display: "flex", gap: 4 }}>
              <input
                type="password"
                aria-label="Control API Key"
                placeholder="Enter key"
                className="tg-select"
                style={{ flex: 1, minWidth: 0 }}
                value={keyInput}
                onChange={(e) => setKeyInput(e.target.value)}
              />
              <button
                type="button"
                className="tg-btn tg-btn--sm"
                onClick={() => void unlockControlKey(keyInput)}
              >
                Unlock
              </button>
            </div>
          </div>
        ) : (
          controlRequired && (
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <span className="tg-mode-reason">Controls unlocked (session memory)</span>
              <button type="button" className="tg-btn tg-btn--sm" onClick={lockControl}>
                Lock
              </button>
            </div>
          )
        )}
        <div className="tg-controls-row">
          {(["live", "replay", "simulation"] as DataMode[]).map((m) => (
            <button
              key={m}
              type="button"
              disabled={isMockMode || isLocked}
              className={`tg-btn tg-btn--sm ${currentMode === m ? "tg-btn--active" : ""}`}
              title={
                isLocked
                  ? "Unlock with key first"
                  : isMockMode
                    ? "Disabled in ?mock=1 mode"
                    : `Switch backend to ${m} mode`
              }
              onClick={() => void setMode(m).catch(() => {})}
            >
              {m.toUpperCase()}
            </button>
          ))}
        </div>
        <div className="tg-mode-reason" title={message?.mode_reason ?? ""}>
          {message?.mode_reason ?? "Waiting for stream..."}
        </div>

        <div className="tg-scenarios-grid">
          {SCENARIOS.map((sc) => {
            const isActive = activeScenarios.has(sc);
            return (
              <button
                key={sc}
                type="button"
                disabled={!scenariosEnabled}
                className={`tg-btn tg-btn--sm ${isActive ? "tg-btn--warn" : ""}`}
                title={
                  isLocked
                    ? "Unlock with key first"
                    : isMockMode
                      ? "Disabled in ?mock=1 mode"
                      : currentMode !== "simulation"
                        ? `Switch to simulation and trigger ${sc}`
                        : `Trigger ${sc} scenario`
                }
                onClick={() => void handleTriggerScenario(sc)}
              >
                {sc}
              </button>
            );
          })}
        </div>

        {actionError && <div className="tg-error-inline">{actionError}</div>}
      </div>

      <div className="tg-section-head">Substation &gt; TX-33-11-01</div>
      <div>
        {monitoredParts.map((part) => {
          const partState = message?.parts[part.id];
          const status = partState?.status ?? "NORMAL";
          const primaryKey = PRIMARY_PART_SENSOR[part.id];
          const reading = primaryKey ? partState?.readings[primaryKey] : undefined;
          const isSelected = selectedPartId === part.id;

          return (
            <button
              key={part.id}
              type="button"
              className={`tg-tree-node ${isSelected ? "tg-tree-node--selected" : ""} ${isStale ? "tg-stale" : ""}`}
              onClick={() => setSelectedPart(part.id)}
            >
              <span className="tg-tree-left">
                <span className={`tg-dot tg-dot--${status.toLowerCase()}`} />
                <span className="tg-tree-label">{part.label}</span>
              </span>
              {reading && (
                <span className="tg-tree-val">
                  {reading.value} {reading.unit}
                </span>
              )}
            </button>
          );
        })}
      </div>
    </aside>
  );
}
