import { useEffect } from "react";
import { useTwinStream, type PlaybackSpeed, type RangePreset } from "../store/useTwinStream";

const PRESETS: Array<{ id: RangePreset; label: string; seconds: number | null }> = [
  { id: "15m", label: "15m", seconds: 900 },
  { id: "1h", label: "1h", seconds: 3600 },
  { id: "6h", label: "6h", seconds: 21600 },
  { id: "all", label: "All", seconds: null },
];

export function TimelineBar() {
  const {
    message,
    displayMessage,
    timeline,
    isHistorical,
    scrubTs,
    rangePreset,
    isPlaying,
    playbackSpeed,
    lastUpdateWallMs,
    setRangePreset,
    setIsPlaying,
    setPlaybackSpeed,
    scrubTo,
    returnToLive,
  } = useTwinStream();

  const maxTs = timeline?.max_ts ?? message?.ts ?? 300;
  const rawMin = timeline?.min_ts ?? 0;
  const presetObj = PRESETS.find((p) => p.id === rangePreset);
  const minTs =
    presetObj?.seconds !== null && presetObj?.seconds !== undefined
      ? Math.max(rawMin, maxTs - presetObj.seconds)
      : rawMin;

  const step = timeline?.step_hint ?? 300;
  const currentTs = isHistorical ? (scrubTs ?? maxTs) : maxTs;
  const span = Math.max(1, maxTs - minTs);

  // Playback loop when playing historical
  useEffect(() => {
    if (!isPlaying) return;
    const id = window.setInterval(() => {
      const next = currentTs + step;
      if (next >= maxTs) {
        setIsPlaying(false);
        returnToLive();
      } else {
        scrubTo(next, true);
      }
    }, Math.max(120, 1000 / playbackSpeed));
    return () => window.clearInterval(id);
  }, [isPlaying, currentTs, maxTs, step, playbackSpeed, setIsPlaying, scrubTo, returnToLive]);

  // Keyboard shortcuts: Left/Right step, Space play/pause, Esc -> LIVE (if historical)
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLSelectElement) return;
      if (e.key === "ArrowLeft") {
        e.preventDefault();
        scrubTo(Math.max(minTs, currentTs - step), true);
      } else if (e.key === "ArrowRight") {
        e.preventDefault();
        const next = currentTs + step;
        if (next >= maxTs) returnToLive();
        else scrubTo(next, true);
      } else if (e.key === " ") {
        e.preventDefault();
        if (!isHistorical) {
          scrubTo(Math.max(minTs, maxTs - step * 3), true);
        }
        setIsPlaying(!isPlaying);
      } else if (e.key === "Escape" && isHistorical) {
        returnToLive();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [minTs, maxTs, currentTs, step, isHistorical, isPlaying, scrubTo, setIsPlaying, returnToLive]);

  const markers = (timeline?.markers ?? []).filter((m) => m.ts >= minTs && m.ts <= maxTs);
  const wallStr = lastUpdateWallMs ? new Date(lastUpdateWallMs).toLocaleTimeString() : "—";

  return (
    <footer className="tg-timeline">
      <div className="tg-tl-group">
        {PRESETS.map((p) => (
          <button
            key={p.id}
            type="button"
            className={`tg-btn tg-btn--sm ${rangePreset === p.id ? "tg-btn--active" : ""}`}
            onClick={() => setRangePreset(p.id)}
          >
            {p.label}
          </button>
        ))}
        <button
          type="button"
          className="tg-btn tg-btn--sm"
          onClick={() => {
            if (!isHistorical) scrubTo(Math.max(minTs, maxTs - step * 3), true);
            setIsPlaying(!isPlaying);
          }}
        >
          {isPlaying ? "PAUSE" : "PLAY"}
        </button>
        <select
          aria-label="Playback speed"
          className="tg-select"
          value={playbackSpeed}
          onChange={(e) => setPlaybackSpeed(Number(e.target.value) as PlaybackSpeed)}
        >
          <option value={1}>1x</option>
          <option value={4}>4x</option>
          <option value={16}>16x</option>
        </select>
      </div>

      <div className="tg-tl-scrubber-wrap">
        <input
          aria-label="Historian timeline scrubber"
          type="range"
          min={minTs}
          max={maxTs}
          step={Math.max(1, Math.round(step / 2))}
          value={Math.min(maxTs, Math.max(minTs, currentTs))}
          onChange={(e) => scrubTo(Number(e.target.value))}
          className="tg-tl-slider"
        />
        <div className="tg-tl-markers">
          {markers.map((m, i) => {
            const pct = ((m.ts - minTs) / span) * 100;
            const cls =
              m.level === "CRITICAL"
                ? "tg-mk--crit"
                : m.level === "WARNING"
                  ? "tg-mk--warn"
                  : m.event_type.startsWith("scenario")
                    ? "tg-mk--scen"
                    : "tg-mk--mode";
            return (
              <button
                key={`${m.ts}-${m.event_type}-${i}`}
                type="button"
                className={`tg-mk ${cls}`}
                style={{ left: `${pct}%` }}
                title={`${m.event_type} @ ${m.ts}s: ${m.detail}`}
                onClick={() => scrubTo(m.ts, true)}
              />
            );
          })}
        </div>
      </div>

      <div className="tg-tl-group">
        <span className="tg-tl-time">
          ts {currentTs.toFixed(0)}s · {displayMessage?.mode.toUpperCase() ?? "—"} · wall {wallStr}
        </span>
        <button
          type="button"
          className={`tg-btn tg-btn--sm ${!isHistorical ? "tg-btn--live" : "tg-btn--warn"}`}
          onClick={returnToLive}
        >
          LIVE
        </button>
      </div>
    </footer>
  );
}
