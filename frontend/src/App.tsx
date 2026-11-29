import { useEffect, useState } from "react";
import { AboutModal } from "./components/AboutModal";
import { AssetTree } from "./components/AssetTree";
import { PartPanel } from "./components/PartPanel";
import { TimelineBar } from "./components/TimelineBar";
import { TopBar } from "./components/TopBar";
import { TwinCanvas } from "./scene/TwinCanvas";
import { useTwinStream } from "./store/useTwinStream";
import type { PartMapFile } from "./types/twin";

export function App() {
  const [partMap, setPartMap] = useState<PartMapFile | null>(null);
  const {
    displayMessage: message,
    isMockMode,
    isHistorical,
    scrubTs,
    schemaError,
    thermalView,
    connectionState,
  } = useTwinStream();

  useEffect(() => {
    fetch("/models/transformer.partmap.json")
      .then((r) => r.json())
      .then((data: PartMapFile) => setPartMap(data))
      .catch((err) => console.error("Failed to load part-map JSON:", err));
  }, []);

  if (!partMap) {
    return (
      <div style={{ padding: 16, fontFamily: "var(--font-mono)", color: "var(--text-secondary)" }}>
        Loading TwinGuard asset model...
      </div>
    );
  }

  const isWaking =
    !message &&
    !isMockMode &&
    (connectionState === "CONNECTING" || connectionState === "RECONNECTING");

  const isAutoFallback =
    message?.mode === "replay" &&
    message.mode_reason.toLowerCase().includes("live fetch failed");

  const topOilQuality =
    message?.parts.tank?.readings.top_oil_temp?.quality_detail ??
    message?.parts.tank?.readings.top_oil_temp?.quality ??
    "—";

  return (
    <div className="tg-shell">
      <TopBar partMapEntries={partMap.parts} />

      {(isWaking || isMockMode || isHistorical || schemaError || isAutoFallback) && (
        <div className="tg-banner-strip">
          {isWaking && (
            <span className="tg-banner tg-banner--warn">
              Waking up the server. Free hosting can take up to a minute.
            </span>
          )}
          {isHistorical && (
            <span className="tg-banner tg-banner--warn">
              HISTORICAL PLAYBACK (ts = {scrubTs?.toFixed(0) ?? message?.ts ?? "—"}s) — LIVE STREAM BUFFERING IN BACKGROUND
            </span>
          )}
          {isMockMode && (
            <span className="tg-banner tg-banner--warn">
              MOCK DATA ACTIVE (?mock=1) — NOT CONNECTED TO LIVE BACKEND
            </span>
          )}
          {schemaError && (
            <span className="tg-banner tg-banner--crit">
              SCHEMA MISMATCH: {schemaError}
            </span>
          )}
          {isAutoFallback && (
            <span className="tg-banner tg-banner--warn">
              AUTO-FALLBACK: {message.mode_reason}
            </span>
          )}
        </div>
      )}

      <main className="tg-main">
        <AssetTree partMapEntries={partMap.parts} />
        <section className="tg-center">
          <TwinCanvas partMap={partMap} />
          {thermalView && (
            <div
              className="tg-thermal-legend"
              title="Visualisation of modelled outputs, not measured infrared thermography."
            >
              <div className="tg-thermal-title">MODELLED THERMAL VIEW</div>
              <div className="tg-thermal-sub">
                Input quality: {topOilQuality} (not IR thermography)
              </div>
              <div className="tg-thermal-bar" />
              <div className="tg-thermal-scale">
                <span>25 °C</span>
                <span>60 °C</span>
                <span>95 °C</span>
                <span>130 °C</span>
              </div>
            </div>
          )}
        </section>
        <PartPanel partMapEntries={partMap.parts} />
      </main>
      <TimelineBar />
      <AboutModal />
    </div>
  );
}
