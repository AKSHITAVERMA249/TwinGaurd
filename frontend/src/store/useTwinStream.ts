import { useEffect } from "react";
import { create } from "zustand";
import {
  LiveProvider,
  type ConnectionState,
  type TwinProvider,
} from "../data/liveProvider";
import { MockProvider } from "../data/mockProvider";
import type {
  DataMode,
  ExplainResponse,
  HistoryPoint,
  PartStatus,
  PersistedAlert,
  TimelineResponse,
  TwinStreamMessage,
} from "../types/twin";

const MAX_HISTORY_POINTS = 60;
const STALE_THRESHOLD_MS = 6500;
const MAX_SNAPSHOT_CACHE = 120;

export type RangePreset = "15m" | "1h" | "6h" | "all";
export type PlaybackSpeed = 1 | 4 | 16;

function getUrlFlags(): { isMock: boolean; isDev: boolean } {
  if (typeof window === "undefined") return { isMock: false, isDev: false };
  const params = new URLSearchParams(window.location.search);
  return {
    isMock: params.get("mock") === "1",
    isDev: params.get("dev") === "1",
  };
}

const { isMock, isDev } = getUrlFlags();
const activeProvider: TwinProvider = isMock ? new MockProvider() : new LiveProvider();
let providerStarted = false;
let staleIntervalId: number | null = null;

const snapshotCache = new Map<number, TwinStreamMessage>();
let scrubDebounceTimer: number | null = null;
let scrubAbort: AbortController | null = null;

interface TwinStoreState {
  message: TwinStreamMessage | null;
  historicalMessage: TwinStreamMessage | null;
  isHistorical: boolean;
  scrubTs: number | null;
  timeline: TimelineResponse | null;
  rangePreset: RangePreset;
  isPlaying: boolean;
  playbackSpeed: PlaybackSpeed;
  persistedAlerts: PersistedAlert[];
  rightTab: "telemetry" | "alerts";
  history: Record<string, HistoryPoint[]>;
  selectedPartId: string | null;
  hoveredPartId: string | null;
  cutaway: boolean;
  thermalView: boolean;
  showTags: boolean;
  showAbout: boolean;
  autoFocusCritical: boolean;
  connectionState: ConnectionState;
  lastUpdateWallMs: number | null;
  isStale: boolean;
  schemaError: string | null;
  actionError: string | null;
  forcedStatus: Record<string, PartStatus>;
  controlApiKey: string;
  controlRequired: boolean;
  controlUnlocked: boolean;
  isMockMode: boolean;
  isDevMode: boolean;
  setControlPolicy: (required: boolean) => void;
  unlockControlKey: (key: string) => Promise<boolean>;
  lockControl: () => void;
  setSelectedPart: (partId: string | null) => void;
  setHoveredPart: (partId: string | null) => void;
  setRightTab: (tab: "telemetry" | "alerts") => void;
  toggleCutaway: () => void;
  toggleThermalView: () => void;
  toggleTags: () => void;
  toggleAutoFocusCritical: () => void;
  setShowAbout: (open: boolean) => void;
  setConnectionState: (state: ConnectionState) => void;
  setSchemaError: (err: string | null) => void;
  setActionError: (err: string | null) => void;
  setRangePreset: (preset: RangePreset) => void;
  setIsPlaying: (playing: boolean) => void;
  setPlaybackSpeed: (speed: PlaybackSpeed) => void;
  scrubTo: (ts: number, immediate?: boolean) => void;
  returnToLive: () => void;
  refreshTimeline: () => Promise<void>;
  refreshAlerts: () => Promise<void>;
  checkStale: () => void;
  pushMessage: (msg: TwinStreamMessage) => void;
  seedHistoryForPart: (partId: string) => void;
  fetchExplain: (partId: string, ts?: number | null) => Promise<ExplainResponse | null>;
  setMode: (mode: DataMode) => Promise<void>;
  triggerScenario: (scenario: string) => Promise<void>;
  forcePartStatus: (partId: string, status: PartStatus | null) => void;
}

export const useTwinStore = create<TwinStoreState>((set, get) => ({
  message: null,
  historicalMessage: null,
  isHistorical: false,
  scrubTs: null,
  timeline: null,
  rangePreset: "all",
  isPlaying: false,
  playbackSpeed: 1,
  persistedAlerts: [],
  rightTab: "telemetry",
  history: {},
  selectedPartId: null,
  hoveredPartId: null,
  cutaway: false,
  thermalView: false,
  showTags: true,
  showAbout: false,
  autoFocusCritical: false,
  connectionState: "CONNECTING",
  lastUpdateWallMs: null,
  isStale: false,
  schemaError: null,
  actionError: null,
  forcedStatus: {},
  controlApiKey: "",
  controlRequired: false,
  controlUnlocked: false,
  isMockMode: isMock,
  isDevMode: isDev,
  setControlPolicy: (controlRequired) => set({ controlRequired }),
  unlockControlKey: async (key) => {
    if (!activeProvider.verifyControlKey) return false;
    const ok = await activeProvider.verifyControlKey(key);
    if (ok) {
      set({ controlApiKey: key, controlUnlocked: true, actionError: null });
    }
    return ok;
  },
  lockControl: () => set({ controlApiKey: "", controlUnlocked: false }),
  setSelectedPart: (partId) => {
    set({ selectedPartId: partId });
    if (partId) {
      get().seedHistoryForPart(partId);
    }
  },
  setHoveredPart: (partId) => set({ hoveredPartId: partId }),
  setRightTab: (rightTab) => {
    set({ rightTab });
    if (rightTab === "alerts") {
      void get().refreshAlerts();
    }
  },
  toggleCutaway: () => set((s) => ({ cutaway: !s.cutaway })),
  toggleThermalView: () => set((s) => ({ thermalView: !s.thermalView })),
  toggleTags: () => set((s) => ({ showTags: !s.showTags })),
  toggleAutoFocusCritical: () => set((s) => ({ autoFocusCritical: !s.autoFocusCritical })),
  setShowAbout: (open) => set({ showAbout: open }),
  setConnectionState: (connectionState) => set({ connectionState }),
  setSchemaError: (schemaError) => set({ schemaError }),
  setActionError: (actionError) => set({ actionError }),
  setRangePreset: (rangePreset) => set({ rangePreset }),
  setIsPlaying: (isPlaying) => set({ isPlaying }),
  setPlaybackSpeed: (playbackSpeed) => set({ playbackSpeed }),
  returnToLive: () => {
    if (scrubDebounceTimer !== null) {
      window.clearTimeout(scrubDebounceTimer);
      scrubDebounceTimer = null;
    }
    if (scrubAbort) {
      scrubAbort.abort();
      scrubAbort = null;
    }
    set({
      isHistorical: false,
      isPlaying: false,
      scrubTs: null,
      historicalMessage: null,
    });
  },
  scrubTo: (ts, immediate = false) => {
    set({ isHistorical: true, scrubTs: ts });
    const cached = snapshotCache.get(ts);
    if (cached) {
      set({ historicalMessage: cached });
      return;
    }

    const runFetch = () => {
      if (!activeProvider.fetchSnapshot) return;
      if (scrubAbort) scrubAbort.abort();
      scrubAbort = new AbortController();
      void activeProvider
        .fetchSnapshot(ts, scrubAbort.signal)
        .then((snap) => {
          if (!snap) return;
          if (snapshotCache.size >= MAX_SNAPSHOT_CACHE) {
            const firstKey = snapshotCache.keys().next().value;
            if (firstKey !== undefined) snapshotCache.delete(firstKey);
          }
          snapshotCache.set(ts, snap);
          snapshotCache.set(snap.ts, snap);
          if (get().isHistorical) {
            set({ historicalMessage: snap });
          }
        })
        .catch((err) => {
          if (err instanceof DOMException && err.name === "AbortError") return;
        });
    };

    if (scrubDebounceTimer !== null) {
      window.clearTimeout(scrubDebounceTimer);
    }
    if (immediate) {
      runFetch();
    } else {
      scrubDebounceTimer = window.setTimeout(runFetch, 100);
    }
  },
  refreshTimeline: async () => {
    if (!activeProvider.fetchTimeline) return;
    const tl = await activeProvider.fetchTimeline();
    if (tl) set({ timeline: tl });
  },
  refreshAlerts: async () => {
    if (!activeProvider.fetchAlerts) return;
    const alerts = await activeProvider.fetchAlerts(200);
    set({ persistedAlerts: alerts });
  },
  checkStale: () => {
    const last = get().lastUpdateWallMs;
    if (last !== null && Date.now() - last > STALE_THRESHOLD_MS) {
      if (!get().isStale) set({ isStale: true });
    }
  },
  pushMessage: (msg) =>
    set((s) => {
      const nextHistory: Record<string, HistoryPoint[]> = { ...s.history };
      for (const part of Object.values(msg.parts)) {
        for (const [sensorId, reading] of Object.entries(part.readings)) {
          const prev = nextHistory[sensorId] ?? [];
          if (prev.length > 0 && prev[prev.length - 1].ts === msg.ts) continue;
          const updated = [...prev, { ts: msg.ts, value: reading.value }];
          nextHistory[sensorId] =
            updated.length > MAX_HISTORY_POINTS
              ? updated.slice(updated.length - MAX_HISTORY_POINTS)
              : updated;
        }
      }

      let nextSelected = s.selectedPartId;
      if (!s.isHistorical && s.autoFocusCritical) {
        const crit = msg.alerts_new.find((a) => a.level === "CRITICAL");
        if (crit) nextSelected = crit.part;
      }

      return {
        message: msg,
        history: nextHistory,
        lastUpdateWallMs: Date.now(),
        isStale: false,
        selectedPartId: nextSelected,
      };
    }),
  seedHistoryForPart: (partId) => {
    if (!activeProvider.fetchHistory) return;
    const part = get().message?.parts[partId];
    if (!part) return;
    for (const sensorId of Object.keys(part.readings)) {
      void activeProvider.fetchHistory(sensorId, MAX_HISTORY_POINTS).then((pts) => {
        if (!pts.length) return;
        set((s) => ({
          history: {
            ...s.history,
            [sensorId]: pts,
          },
        }));
      });
    }
  },
  fetchExplain: async (partId, ts) => {
    if (!activeProvider.fetchExplain) return null;
    return activeProvider.fetchExplain(partId, ts);
  },
  setMode: async (mode) => {
    if (!activeProvider.setMode) {
      set({ actionError: "Mode switching requires live backend (disable ?mock=1)" });
      return;
    }
    await activeProvider.setMode(mode, "Operator switched mode", get().controlApiKey);
    void get().refreshTimeline();
  },
  triggerScenario: async (scenario) => {
    if (!activeProvider.triggerScenario) {
      set({ actionError: "Scenarios require live backend (disable ?mock=1)" });
      return;
    }
    await activeProvider.triggerScenario(scenario, get().controlApiKey);
    void get().refreshTimeline();
  },
  forcePartStatus: (partId, status) => {
    set((s) => {
      const next = { ...s.forcedStatus };
      if (status === null) delete next[partId];
      else next[partId] = status;
      return { forcedStatus: next };
    });
    activeProvider.forcePartStatus?.(partId, status);
  },
}));

export function useTwinStream() {
  const store = useTwinStore();

  useEffect(() => {
    if (!providerStarted) {
      providerStarted = true;
      activeProvider.start({
        onMessage: (msg) => {
          useTwinStore.getState().pushMessage(msg);
          void useTwinStore.getState().refreshTimeline();
        },
        onConnectionChange: (st) => useTwinStore.getState().setConnectionState(st),
        onSchemaError: (err) => useTwinStore.getState().setSchemaError(err),
        onActionError: (err) => useTwinStore.getState().setActionError(err),
        onControlPolicy: (req) => useTwinStore.getState().setControlPolicy(req),
      });
      if (staleIntervalId === null) {
        staleIntervalId = window.setInterval(() => useTwinStore.getState().checkStale(), 1000);
      }
    }
  }, []);

  const displayMessage =
    store.isHistorical && store.historicalMessage
      ? store.historicalMessage
      : store.message;

  return {
    ...store,
    displayMessage,
  };
}
