import { Html } from "@react-three/drei";
import { useFrame, useThree } from "@react-three/fiber";
import { useState } from "react";
import * as THREE from "three";
import { PRIMARY_PART_SENSOR } from "../data/sensorMeta";
import type { PartMapEntry, PartState } from "../types/twin";
import { resolveTankFraction, type ResolvedBBox } from "./ProceduralParts";

interface CalloutTagsProps {
  partMapEntries: PartMapEntry[];
  partsData: Record<string, PartState>;
  objectMap: Record<string, THREE.Object3D>;
  tankBBox: ResolvedBBox | null;
  selectedPartId: string | null;
  hoveredPartId: string | null;
  cutaway: boolean;
  showTags: boolean;
  isStale: boolean;
  onSelect: (partId: string) => void;
}

const DEFAULT_TAG_IDS = new Set([
  "tank",
  "bushing_hv_1",
  "bushing_lv_1",
  "radiator_bank",
  "conservator",
  "oltc",
]);

const INTERNAL_TAG_IDS = new Set(["core", "winding_hv", "winding_lv"]);

export function CalloutTags({
  partMapEntries,
  partsData,
  objectMap,
  tankBBox,
  selectedPartId,
  hoveredPartId,
  cutaway,
  showTags,
  isStale,
  onSelect,
}: CalloutTagsProps) {
  const { camera } = useThree();
  const [camDist, setCamDist] = useState(2.8);

  useFrame(() => {
    const d = camera.position.length();
    if (Math.abs(d - camDist) > 0.15) setCamDist(d);
  });

  if (!showTags || camDist > 5.5) return null;

  return (
    <group name="callout-tags">
      {partMapEntries
        .filter((e) => {
          if (e.decorative) return false;
          if (e.id === selectedPartId || e.id === hoveredPartId) return true;
          if (partsData[e.id]?.status && partsData[e.id].status !== "NORMAL") return true;
          if (cutaway && INTERNAL_TAG_IDS.has(e.id)) return true;
          return DEFAULT_TAG_IDS.has(e.id);
        })
        .map((entry) => {
          const partState = partsData[entry.id];
          const primaryKey = PRIMARY_PART_SENSOR[entry.id];
          const reading = primaryKey ? partState?.readings[primaryKey] : undefined;
          if (!reading) return null;

          let pos: THREE.Vector3 | null = null;
          if (entry.worldAnchor) {
            pos = new THREE.Vector3(...entry.worldAnchor);
          } else if (entry.procedural && tankBBox) {
            pos = resolveTankFraction(tankBBox, entry.anchor);
          } else if (objectMap[entry.id]) {
            const box = new THREE.Box3().setFromObject(objectMap[entry.id]);
            const center = new THREE.Vector3();
            box.getCenter(center);
            center.y = box.max.y + 0.04;
            pos = center;
          }
          if (!pos) return null;

          const status = partState?.status ?? "NORMAL";
          const isSelected = selectedPartId === entry.id;

          return (
            <Html
              key={entry.id}
              position={[pos.x, pos.y, pos.z]}
              center
              distanceFactor={2.6}
              zIndexRange={[10, 0]}
            >
              <button
                type="button"
                className={`tg-tag tg-tag--${status.toLowerCase()} ${isSelected ? "tg-tag--selected" : ""} ${isStale ? "tg-stale" : ""}`}
                onClick={(ev) => {
                  ev.stopPropagation();
                  onSelect(entry.id);
                }}
              >
                <span className="tg-tag-leader" />
                <span className={`tg-dot tg-dot--${status.toLowerCase()}`} />
                <span className="tg-tag-id">{entry.label}</span>
                <span className="tg-tag-val">
                  {reading.value} {reading.unit}
                </span>
              </button>
            </Html>
          );
        })}
    </group>
  );
}
