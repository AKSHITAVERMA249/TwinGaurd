import type {
  DataMode,
  ExplainResponse,
  HistoryPoint,
  PartStatus,
  PersistedAlert,
  TimelineResponse,
  TwinStreamMessage,
} from "../types/twin";

export type ConnectionState =
  | "CONNECTING"
  | "LIVE STREAM"
  | "RECONNECTING"
  | "DISCONNECTED";

export interface TwinProviderCallbacks {
  onMessage: (msg: TwinStreamMessage) => void;
  onConnectionChange?: (state: ConnectionState) => void;
  onSchemaError?: (err: string | null) => void;
  onActionError?: (err: string | null) => void;
  onControlPolicy?: (controlRequired: boolean) => void;
}

export interface TwinProvider {
  start(callbacks: TwinProviderCallbacks): void;
  stop(): void;
  verifyControlKey?(apiKey: string): Promise<boolean>;
  setMode?(mode: DataMode, reason?: string, apiKey?: string): Promise<void>;
  triggerScenario?(scenario: string, apiKey?: string): Promise<void>;
  fetchHistory?(sensorId: string, step?: number): Promise<HistoryPoint[]>;
  fetchSnapshot?(ts: number, signal?: AbortSignal): Promise<TwinStreamMessage | null>;
  fetchTimeline?(fromTs?: number, toTs?: number): Promise<TimelineResponse | null>;
  fetchAlerts?(limit?: number): Promise<PersistedAlert[]>;
  fetchExplain?(partId: string, ts?: number | null): Promise<ExplainResponse | null>;
  forcePartStatus?(partId: string, status: PartStatus | null): void;
}

export function isValidTwinMessage(data: unknown): data is TwinStreamMessage {
  if (!data || typeof data !== "object") return false;
  const d = data as Record<string, unknown>;
  if (typeof d.ts !== "number") return false;
  if (d.mode !== "live" && d.mode !== "replay" && d.mode !== "simulation") return false;
  if (typeof d.mode_reason !== "string") return false;
  if (typeof d.asset_id !== "string") return false;
  if (!d.health || typeof d.health !== "object") return false;
  const h = d.health as Record<string, unknown>;
  if (typeof h.score !== "number" || !Array.isArray(h.factors)) return false;
  if (!d.parts || typeof d.parts !== "object") return false;
  if (!Array.isArray(d.alerts_new) || !Array.isArray(d.alerts_active)) return false;
  return true;
}

export class LiveProvider implements TwinProvider {
  private readonly apiUrl: string;
  private readonly wsUrl: string;
  private callbacks: TwinProviderCallbacks | null = null;
  private ws: WebSocket | null = null;
  private reconnectTimer: number | null = null;
  private backoffMs = 1000;
  private stopped = false;

  constructor(
    apiUrl = import.meta.env.VITE_API_URL || "",
    wsUrl = import.meta.env.VITE_WS_URL || ""
  ) {
    this.apiUrl = apiUrl.replace(/\/$/, "");
    if (wsUrl) {
      this.wsUrl = wsUrl;
    } else if (this.apiUrl) {
      const wsProto = this.apiUrl.startsWith("https://") ? "wss://" : "ws://";
      const hostPart = this.apiUrl.replace(/^https?:\/\//, "");
      this.wsUrl = `${wsProto}${hostPart}/ws`;
    } else if (typeof window !== "undefined") {
      const wsProto = window.location.protocol === "https:" ? "wss:" : "ws:";
      this.wsUrl = `${wsProto}//${window.location.host}/ws`;
    } else {
      this.wsUrl = "ws://127.0.0.1:8000/ws";
    }
  }

  start(callbacks: TwinProviderCallbacks): void {
    this.stopped = false;
    this.callbacks = callbacks;
    this.callbacks.onConnectionChange?.("CONNECTING");
    void this.bootstrapAndConnect();
  }

  stop(): void {
    this.stopped = true;
    if (this.reconnectTimer !== null) {
      window.clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
    if (this.ws) {
      this.ws.close();
      this.ws = null;
    }
    this.callbacks?.onConnectionChange?.("DISCONNECTED");
    this.callbacks = null;
  }

  private async bootstrapAndConnect(): Promise<void> {
    try {
      const healthResp = await fetch(`${this.apiUrl}/health`);
      if (healthResp.ok) {
        const h = (await healthResp.json()) as { control_required?: boolean };
        this.callbacks?.onControlPolicy?.(Boolean(h.control_required));
      }
      await fetch(`${this.apiUrl}/assets`);
      const stateResp = await fetch(`${this.apiUrl}/state`);
      if (stateResp.ok) {
        const data: unknown = await stateResp.json();
        if (isValidTwinMessage(data)) {
          this.callbacks?.onSchemaError?.(null);
          this.callbacks?.onMessage(data);
        } else {
          const msg = "Schema mismatch on GET /state";
          console.error(msg, data);
          this.callbacks?.onSchemaError?.(msg);
        }
      }
    } catch (err) {
      console.warn("Bootstrap fetch failed, will connect/retry WS:", err);
    }
    if (!this.stopped) {
      this.connectWs();
    }
  }

  private connectWs(): void {
    if (this.stopped) return;
    try {
      const ws = new WebSocket(this.wsUrl);
      this.ws = ws;

      ws.onopen = () => {
        this.backoffMs = 1000;
        this.callbacks?.onConnectionChange?.("LIVE STREAM");
      };

      ws.onmessage = (ev) => {
        try {
          const parsed: unknown = JSON.parse(String(ev.data));
          if (isValidTwinMessage(parsed)) {
            this.callbacks?.onSchemaError?.(null);
            this.callbacks?.onConnectionChange?.("LIVE STREAM");
            this.callbacks?.onMessage(parsed);
          } else {
            const msg = "Schema mismatch on WebSocket /ws payload";
            console.error(msg, parsed);
            this.callbacks?.onSchemaError?.(msg);
          }
        } catch (err) {
          const msg = `Invalid JSON from /ws: ${String(err)}`;
          console.error(msg);
          this.callbacks?.onSchemaError?.(msg);
        }
      };

      ws.onerror = () => {
        // onclose will trigger reconnect
      };

      ws.onclose = () => {
        this.ws = null;
        if (this.stopped) {
          this.callbacks?.onConnectionChange?.("DISCONNECTED");
          return;
        }
        this.callbacks?.onConnectionChange?.(
          this.backoffMs >= 4000 ? "DISCONNECTED" : "RECONNECTING"
        );
        const delay = this.backoffMs;
        this.backoffMs = Math.min(15000, this.backoffMs * 2);
        this.reconnectTimer = window.setTimeout(() => this.connectWs(), delay);
      };
    } catch {
      this.callbacks?.onConnectionChange?.("DISCONNECTED");
    }
  }

  async verifyControlKey(apiKey: string): Promise<boolean> {
    try {
      this.callbacks?.onActionError?.(null);
      const resp = await fetch(`${this.apiUrl}/control/verify`, {
        method: "POST",
        headers: { "X-API-Key": apiKey },
      });
      if (resp.ok) return true;
      this.callbacks?.onActionError?.("Invalid control key.");
      return false;
    } catch {
      this.callbacks?.onActionError?.("Unable to verify control key (server unreachable).");
      return false;
    }
  }

  async setMode(mode: DataMode, reason = "Operator switched mode", apiKey = ""): Promise<void> {
    try {
      this.callbacks?.onActionError?.(null);
      const headers: Record<string, string> = { "Content-Type": "application/json" };
      if (apiKey) headers["X-API-Key"] = apiKey;
      const resp = await fetch(`${this.apiUrl}/mode`, {
        method: "POST",
        headers,
        body: JSON.stringify({ mode, reason }),
      });
      if (!resp.ok) {
        const detail = await resp.text();
        throw new Error(`POST /mode failed (${resp.status}): ${detail}`);
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      this.callbacks?.onActionError?.(msg);
      throw err;
    }
  }

  async triggerScenario(scenario: string, apiKey = ""): Promise<void> {
    try {
      this.callbacks?.onActionError?.(null);
      const headers: Record<string, string> = { "Content-Type": "application/json" };
      if (apiKey) headers["X-API-Key"] = apiKey;
      const resp = await fetch(`${this.apiUrl}/scenario`, {
        method: "POST",
        headers,
        body: JSON.stringify({ scenario }),
      });
      if (!resp.ok) {
        const detail = await resp.text();
        throw new Error(`POST /scenario failed (${resp.status}): ${detail}`);
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      this.callbacks?.onActionError?.(msg);
      throw err;
    }
  }

  async fetchHistory(sensorId: string, step = 60): Promise<HistoryPoint[]> {
    const resp = await fetch(
      `${this.apiUrl}/history?sensor=${encodeURIComponent(sensorId)}&step=${step}`
    );
    if (!resp.ok) return [];
    const data = (await resp.json()) as { points?: Array<{ ts: number; value: number }> };
    return (data.points ?? []).map((p) => ({ ts: p.ts, value: p.value }));
  }

  async fetchSnapshot(ts: number, signal?: AbortSignal): Promise<TwinStreamMessage | null> {
    const resp = await fetch(`${this.apiUrl}/snapshot?ts=${encodeURIComponent(ts)}`, { signal });
    if (!resp.ok) return null;
    const data: unknown = await resp.json();
    return isValidTwinMessage(data) ? data : null;
  }

  async fetchTimeline(fromTs?: number, toTs?: number): Promise<TimelineResponse | null> {
    const params = new URLSearchParams();
    if (fromTs !== undefined) params.set("from", String(fromTs));
    if (toTs !== undefined) params.set("to", String(toTs));
    const qs = params.toString();
    const resp = await fetch(`${this.apiUrl}/timeline${qs ? `?${qs}` : ""}`);
    if (!resp.ok) return null;
    return (await resp.json()) as TimelineResponse;
  }

  async fetchAlerts(limit = 200): Promise<PersistedAlert[]> {
    const resp = await fetch(`${this.apiUrl}/alerts?limit=${limit}`);
    if (!resp.ok) return [];
    const data = (await resp.json()) as { alerts?: PersistedAlert[] };
    return data.alerts ?? [];
  }

  async fetchExplain(partId: string, ts?: number | null): Promise<ExplainResponse | null> {
    const params = new URLSearchParams({ part_id: partId });
    if (ts !== undefined && ts !== null) params.set("ts", String(ts));
    const resp = await fetch(`${this.apiUrl}/explain?${params.toString()}`);
    if (!resp.ok) return null;
    return (await resp.json()) as ExplainResponse;
  }
}
