import { describe, expect, it } from "vitest";
import * as THREE from "three";
import { isValidTwinMessage } from "./liveProvider";
import { resolveTankFraction } from "../scene/ProceduralParts";

describe("isValidTwinMessage", () => {
  it("accepts a valid TwinStreamMessage", () => {
    const valid = {
      ts: 300,
      mode: "simulation",
      mode_reason: "Initial mode",
      asset_id: "tx-33-11-01",
      active_scenarios: [],
      replay_mae_degc: null,
      health: { score: 100, factors: [] },
      parts: {
        tank: { status: "NORMAL", readings: {} },
      },
      alerts_new: [],
      alerts_active: [],
    };
    expect(isValidTwinMessage(valid)).toBe(true);
  });

  it("rejects malformed or missing-field messages", () => {
    expect(isValidTwinMessage(null)).toBe(false);
    expect(isValidTwinMessage({})).toBe(false);
    expect(isValidTwinMessage({ ts: "bad", mode: "simulation" })).toBe(false);
    expect(
      isValidTwinMessage({
        ts: 100,
        mode: "unknown_mode",
        mode_reason: "x",
        asset_id: "a",
        health: { score: 100, factors: [] },
        parts: {},
        alerts_new: [],
        alerts_active: [],
      })
    ).toBe(false);
  });
});

describe("resolveTankFraction", () => {
  it("resolves 0-1 fractions relative to tank bounding box", () => {
    const bbox = {
      min: new THREE.Vector3(-0.5, 0.0, -0.25),
      max: new THREE.Vector3(0.5, 1.0, 0.25),
      size: new THREE.Vector3(1.0, 1.0, 0.5),
    };
    const center = resolveTankFraction(bbox, [0.5, 0.5, 0.5]);
    expect(center.x).toBeCloseTo(0.0);
    expect(center.y).toBeCloseTo(0.5);
    expect(center.z).toBeCloseTo(0.0);

    const side = resolveTankFraction(bbox, [1.0, 0.0, 0.0]);
    expect(side.x).toBeCloseTo(0.5);
    expect(side.y).toBeCloseTo(0.0);
    expect(side.z).toBeCloseTo(-0.25);
  });
});
