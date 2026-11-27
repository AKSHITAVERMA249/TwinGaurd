import { useFrame } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import * as THREE from "three";
import type { PartMapEntry, PartStatus } from "../types/twin";
import { createThermalMaterial } from "./thermalMaterial";
import type { ThermalTemps } from "./TransformerModel";

export interface ResolvedBBox {
  min: THREE.Vector3;
  max: THREE.Vector3;
  size: THREE.Vector3;
}

export function resolveTankFraction(
  tankBBox: ResolvedBBox,
  frac: [number, number, number]
): THREE.Vector3 {
  return new THREE.Vector3(
    tankBBox.min.x + frac[0] * tankBBox.size.x,
    tankBBox.min.y + frac[1] * tankBBox.size.y,
    tankBBox.min.z + frac[2] * tankBBox.size.z
  );
}

export function resolveTankSize(
  tankBBox: ResolvedBBox,
  frac: [number, number, number]
): THREE.Vector3 {
  return new THREE.Vector3(
    frac[0] * tankBBox.size.x,
    frac[1] * tankBBox.size.y,
    frac[2] * tankBBox.size.z
  );
}

function statusEmissive(
  status: PartStatus,
  isSelected: boolean,
  isHovered: boolean
): { color: string; intensity: number } {
  if (status === "CRITICAL") return { color: "#dc2626", intensity: isSelected ? 0.75 : 0.45 };
  if (status === "WARNING") return { color: "#d97706", intensity: isSelected ? 0.65 : 0.35 };
  if (isSelected) return { color: "#2dd4bf", intensity: 0.35 };
  if (isHovered) return { color: "#94a3b8", intensity: 0.25 };
  return { color: "#000000", intensity: 0 };
}

interface ProceduralPartsProps {
  entries: PartMapEntry[];
  tankBBox: ResolvedBBox;
  statuses: Record<string, PartStatus>;
  selectedPartId: string | null;
  hoveredPartId: string | null;
  cutaway: boolean;
  thermalView: boolean;
  temps: ThermalTemps;
  fanStage: number;
  onSelect: (partId: string, obj: THREE.Object3D) => void;
  onHover: (partId: string | null) => void;
  registerObject: (partId: string, obj: THREE.Object3D | null) => void;
}

export function ProceduralParts({
  entries,
  tankBBox,
  statuses,
  selectedPartId,
  hoveredPartId,
  cutaway,
  thermalView,
  temps,
  fanStage,
  onSelect,
  onHover,
  registerObject,
}: ProceduralPartsProps) {
  const fanBladeRef1 = useRef<THREE.Group>(null);
  const fanBladeRef2 = useRef<THREE.Group>(null);
  const criticalMatRefs = useRef<Record<string, THREE.MeshStandardMaterial>>({});

  const windingHvThermal = useMemo(() => {
    const tm = createThermalMaterial("#b86b35", 0.35, 0.65, { transparent: true, opacity: 0.85 });
    return tm;
  }, []);

  const windingLvThermal = useMemo(() => {
    const tm = createThermalMaterial("#d1934b", 0.35, 0.65);
    return tm;
  }, []);

  windingHvThermal.uniforms.uThermalActive.value = thermalView ? 1 : 0;
  windingHvThermal.uniforms.uMinY.value = tankBBox.min.y + tankBBox.size.y * 0.15;
  windingHvThermal.uniforms.uMaxY.value = tankBBox.min.y + tankBBox.size.y * 0.78;
  windingHvThermal.uniforms.uTempBottom.value = temps.topOil;
  windingHvThermal.uniforms.uTempTop.value = temps.hotspot;

  windingLvThermal.uniforms.uThermalActive.value = thermalView ? 1 : 0;
  windingLvThermal.uniforms.uMinY.value = tankBBox.min.y + tankBBox.size.y * 0.17;
  windingLvThermal.uniforms.uMaxY.value = tankBBox.min.y + tankBBox.size.y * 0.75;
  windingLvThermal.uniforms.uTempBottom.value = temps.topOil;
  windingLvThermal.uniforms.uTempTop.value = temps.windingLv;

  useFrame(({ clock }, delta) => {
    const speed = fanStage === 0 ? 0.4 : fanStage === 1 ? 3.5 : 7.0;
    if (fanBladeRef1.current) fanBladeRef1.current.rotation.z += delta * speed;
    if (fanBladeRef2.current) fanBladeRef2.current.rotation.z += delta * speed;

    const pulse = 0.3 + 0.5 * (0.5 + 0.5 * Math.sin(clock.elapsedTime * 5.0));
    for (const [id, mat] of Object.entries(criticalMatRefs.current)) {
      if (statuses[id] === "CRITICAL" && mat) {
        mat.emissiveIntensity = pulse;
      }
    }
  });

  return (
    <group name="procedural-parts">
      {entries
        .filter((e) => e.procedural && !e.cloneOf)
        .map((entry) => {
          const pos = resolveTankFraction(tankBBox, entry.anchor);
          const sz = entry.sizeFraction
            ? resolveTankSize(tankBBox, entry.sizeFraction)
            : new THREE.Vector3(0.15, 0.15, 0.15);
          const status = statuses[entry.id] ?? "NORMAL";
          const isSel = selectedPartId === entry.id;
          const isHov = hoveredPartId === entry.id;
          const em = statusEmissive(status, isSel, isHov);
          const dimmed = selectedPartId !== null && !isSel;
          const opacity = dimmed ? 0.55 : 1.0;

          const bindEvents = {
            onClick: (ev: { stopPropagation: () => void; object: THREE.Object3D }) => {
              ev.stopPropagation();
              onSelect(entry.id, ev.object);
            },
            onPointerOver: (ev: { stopPropagation: () => void }) => {
              ev.stopPropagation();
              onHover(entry.id);
              document.body.style.cursor = "pointer";
            },
            onPointerOut: () => {
              onHover(null);
              document.body.style.cursor = "default";
            },
          };

          if (entry.id === "core") {
            if (!cutaway) return null;
            const limbSpacing = sz.x * 0.34;
            return (
              <group
                key={entry.id}
                name={entry.id}
                position={pos}
                ref={(el) => registerObject(entry.id, el)}
                {...bindEvents}
              >
                {/* 3 vertical laminated core limbs */}
                {[-limbSpacing, 0, limbSpacing].map((lx, i) => (
                  <mesh key={i} position={[lx, 0, 0]} castShadow>
                    <boxGeometry args={[sz.x * 0.16, sz.y, sz.z * 0.45]} />
                    <meshStandardMaterial
                      color="#4a525a"
                      roughness={0.45}
                      metalness={0.8}
                      emissive={em.color}
                      emissiveIntensity={em.intensity}
                      transparent={dimmed}
                      opacity={opacity}
                    />
                  </mesh>
                ))}
                {/* Top & bottom yokes */}
                {[-sz.y * 0.44, sz.y * 0.44].map((yy, i) => (
                  <mesh key={i} position={[0, yy, 0]} castShadow>
                    <boxGeometry args={[sz.x * 0.9, sz.y * 0.12, sz.z * 0.48]} />
                    <meshStandardMaterial
                      color="#4a525a"
                      roughness={0.45}
                      metalness={0.8}
                      emissive={em.color}
                      emissiveIntensity={em.intensity}
                    />
                  </mesh>
                ))}
              </group>
            );
          }

          if (entry.id === "winding_hv" || entry.id === "winding_lv") {
            if (!cutaway) return null;
            const isHv = entry.id === "winding_hv";
            const radius = isHv ? sz.x * 0.115 : sz.x * 0.085;
            const limbSpacing = sz.x * 0.34;
            const mat = isHv ? windingHvThermal.material : windingLvThermal.material;
            mat.emissive.set(em.color);
            mat.emissiveIntensity = em.intensity;
            if (status === "CRITICAL") {
              criticalMatRefs.current[entry.id] = mat;
            }
            return (
              <group
                key={entry.id}
                name={entry.id}
                position={[pos.x, tankBBox.min.y + tankBBox.size.y * 0.46, tankBBox.min.z + tankBBox.size.z * 0.5]}
                ref={(el) => registerObject(entry.id, el)}
                {...bindEvents}
              >
                {[-limbSpacing, 0, limbSpacing].map((lx, i) => (
                  <mesh key={i} position={[lx, 0, 0]} castShadow material={mat}>
                    <cylinderGeometry args={[radius, radius, sz.y, 20]} />
                  </mesh>
                ))}
              </group>
            );
          }

          if (entry.id === "fans") {
            const r = Math.min(sz.x, sz.y) * 0.24;
            return (
              <group
                key={entry.id}
                name={entry.id}
                position={pos}
                ref={(el) => registerObject(entry.id, el)}
                {...bindEvents}
              >
                {[-sz.x * 0.26, sz.x * 0.26].map((fx, i) => (
                  <group key={i} position={[fx, 0, 0]}>
                    <mesh rotation={[Math.PI / 2, 0, 0]} castShadow>
                      <cylinderGeometry args={[r, r, 0.04, 18, 1, true]} />
                      <meshStandardMaterial
                        color="#3b444b"
                        roughness={0.6}
                        metalness={0.7}
                        side={THREE.DoubleSide}
                        emissive={em.color}
                        emissiveIntensity={em.intensity}
                      />
                    </mesh>
                    <group ref={i === 0 ? fanBladeRef1 : fanBladeRef2}>
                      <mesh>
                        <boxGeometry args={[r * 1.65, 0.018, 0.008]} />
                        <meshStandardMaterial color="#64707a" roughness={0.4} metalness={0.8} />
                      </mesh>
                      <mesh rotation={[0, 0, Math.PI / 2]}>
                        <boxGeometry args={[r * 1.65, 0.018, 0.008]} />
                        <meshStandardMaterial color="#64707a" roughness={0.4} metalness={0.8} />
                      </mesh>
                    </group>
                  </group>
                ))}
              </group>
            );
          }

          if (entry.id === "buchholz") {
            return (
              <group
                key={entry.id}
                name={entry.id}
                position={pos}
                ref={(el) => registerObject(entry.id, el)}
                {...bindEvents}
              >
                <mesh rotation={[0, 0, Math.PI / 3]} castShadow>
                  <cylinderGeometry args={[0.022, 0.022, 0.14, 14]} />
                  <meshStandardMaterial
                    color="#4b5652"
                    roughness={0.5}
                    metalness={0.6}
                    emissive={em.color}
                    emissiveIntensity={em.intensity}
                  />
                </mesh>
                <mesh castShadow>
                  <boxGeometry args={[0.065, 0.055, 0.055]} />
                  <meshStandardMaterial
                    color="#394349"
                    roughness={0.5}
                    metalness={0.65}
                    emissive={em.color}
                    emissiveIntensity={em.intensity}
                  />
                </mesh>
              </group>
            );
          }

          if (entry.id === "oltc") {
            return (
              <group
                key={entry.id}
                name={entry.id}
                position={pos}
                ref={(el) => registerObject(entry.id, el)}
                {...bindEvents}
              >
                <mesh castShadow>
                  <boxGeometry args={[sz.x, sz.y, sz.z]} />
                  <meshStandardMaterial
                    color="#46514d"
                    roughness={0.55}
                    metalness={0.45}
                    emissive={em.color}
                    emissiveIntensity={em.intensity}
                  />
                </mesh>
                {/* Drive motor box */}
                <mesh position={[sz.x * 0.45, -sz.y * 0.25, 0]} castShadow>
                  <boxGeometry args={[0.05, 0.12, 0.09]} />
                  <meshStandardMaterial color="#2e353b" roughness={0.6} metalness={0.6} />
                </mesh>
              </group>
            );
          }

          if (entry.id === "site") {
            return (
              <group
                key={entry.id}
                name={entry.id}
                position={[pos.x, 0.025, pos.z]}
                ref={(el) => registerObject(entry.id, el)}
                {...bindEvents}
              >
                <mesh>
                  <boxGeometry args={[0.14, 0.015, 0.14]} />
                  <meshStandardMaterial
                    color="#475569"
                    roughness={0.7}
                    metalness={0.3}
                    emissive={em.color}
                    emissiveIntensity={em.intensity}
                  />
                </mesh>
              </group>
            );
          }

          return null;
        })}
    </group>
  );
}
