import { useGLTF } from "@react-three/drei";
import { useFrame } from "@react-three/fiber";
import { useEffect, useMemo, useRef, useState } from "react";
import * as THREE from "three";
import type { PartMapEntry, PartMapFile, PartStatus } from "../types/twin";
import {
  ProceduralParts,
  resolveTankFraction,
  type ResolvedBBox,
} from "./ProceduralParts";
import { createThermalMaterial, type ThermalUniforms } from "./thermalMaterial";

export interface ThermalTemps {
  topOil: number;
  bottomOil: number;
  hotspot: number;
  windingLv: number;
  radInlet: number;
  radOutlet: number;
}

interface TransformerModelProps {
  partMap: PartMapFile;
  statuses: Record<string, PartStatus>;
  selectedPartId: string | null;
  hoveredPartId: string | null;
  cutaway: boolean;
  thermalView: boolean;
  temps: ThermalTemps;
  fanStage: number;
  onSelect: (partId: string, obj: THREE.Object3D) => void;
  onHover: (partId: string | null) => void;
  onRegistryReady: (objects: Record<string, THREE.Object3D>, tankBBox: ResolvedBBox) => void;
}

export function TransformerModel({
  partMap,
  statuses,
  selectedPartId,
  hoveredPartId,
  cutaway,
  thermalView,
  temps,
  fanStage,
  onSelect,
  onHover,
  onRegistryReady,
}: TransformerModelProps) {
  const gltf = useGLTF("/models/transformer.glb");
  const rootRef = useRef<THREE.Group>(null);
  const objectMapRef = useRef<Record<string, THREE.Object3D>>({});
  const [tankBBox, setTankBBox] = useState<ResolvedBBox | null>(null);
  const partMaterialsRef = useRef<Record<string, THREE.MeshStandardMaterial>>({});
  const thermalUniformsRef = useRef<Record<string, ThermalUniforms>>({});

  // Clone scene once so material mutations never pollute the cached GLTF
  const sceneClone = useMemo(() => gltf.scene.clone(true), [gltf.scene]);

  // Build lookup: nodeName -> PartMapEntry
  const nodeToEntry = useMemo(() => {
    const map: Record<string, PartMapEntry> = {};
    for (const p of partMap.parts) {
      if (p.nodeName) map[p.nodeName] = p;
    }
    return map;
  }, [partMap]);

  // Create industrial PBR materials & clean up on unmount
  const materials = useMemo(() => {
    const tankPaint = new THREE.MeshStandardMaterial({
      color: "#4a5752",
      roughness: 0.56,
      metalness: 0.3,
    });
    const tankCutaway = new THREE.MeshStandardMaterial({
      color: "#4a5752",
      roughness: 0.56,
      metalness: 0.3,
      transparent: true,
      opacity: 0.18,
      depthWrite: false,
    });
    const radiatorPaint = new THREE.MeshStandardMaterial({
      color: "#3f4b47",
      roughness: 0.52,
      metalness: 0.42,
    });
    const porcelain = new THREE.MeshPhysicalMaterial({
      color: "#6e4230",
      roughness: 0.16,
      metalness: 0.05,
      clearcoat: 0.85,
      clearcoatRoughness: 0.12,
    });
    return { tankPaint, tankCutaway, radiatorPaint, porcelain };
  }, []);

  useEffect(() => {
    return () => {
      materials.tankPaint.dispose();
      materials.tankCutaway.dispose();
      materials.radiatorPaint.dispose();
      materials.porcelain.dispose();
    };
  }, [materials]);

  // Assign per-part cloned materials and compute tank world bbox
  useEffect(() => {
    const meshRefs: Record<string, THREE.Object3D> = {};
    let tankNode: THREE.Object3D | null = null;

    sceneClone.updateMatrixWorld(true);
    sceneClone.traverse((obj) => {
      const mesh = obj as THREE.Mesh;
      if (!mesh.isMesh) return;
      mesh.castShadow = true;
      mesh.receiveShadow = true;

      const entry = nodeToEntry[mesh.name];
      if (!entry) return;

      if (mesh.name === "tank") {
        tankNode = mesh;
      }
      if (!entry.decorative) {
        meshRefs[entry.id] = mesh;
      }
    });

    if (tankNode) {
      const box = new THREE.Box3().setFromObject(tankNode);
      const size = new THREE.Vector3();
      box.getSize(size);
      const resolved: ResolvedBBox = { min: box.min.clone(), max: box.max.clone(), size };
      setTankBBox(resolved);
      objectMapRef.current = { ...objectMapRef.current, ...meshRefs };
      onRegistryReady(objectMapRef.current, resolved);
    }
  }, [sceneClone, nodeToEntry, onRegistryReady]);

  // Update per-part materials, cutaway transparency, thermal uniforms, and status tints
  useEffect(() => {
    const nextMats: Record<string, THREE.MeshStandardMaterial> = {};
    const nextUniforms: Record<string, ThermalUniforms> = {};

    sceneClone.traverse((obj) => {
      const mesh = obj as THREE.Mesh;
      if (!mesh.isMesh) return;
      const entry = nodeToEntry[mesh.name];
      if (!entry) return;

      const isThermalPart =
        mesh.name === "tank" || mesh.name === "radiator_bank" || mesh.name === "conservator";

      let mat: THREE.MeshStandardMaterial;
      if (thermalView && isThermalPart) {
        const tm = createThermalMaterial("#4a5752", 0.56, 0.3, {
          transparent: mesh.name === "tank" && cutaway,
          opacity: mesh.name === "tank" && cutaway ? 0.18 : 1.0,
          depthWrite: !(mesh.name === "tank" && cutaway),
        });
        mat = tm.material;
        tm.uniforms.uThermalActive.value = 1;
        tm.uniforms.uMinY.value = tankBBox?.min.y ?? 0;
        tm.uniforms.uMaxY.value = tankBBox?.max.y ?? 1.2;
        if (mesh.name === "radiator_bank") {
          tm.uniforms.uTempBottom.value = temps.radOutlet;
          tm.uniforms.uTempTop.value = temps.radInlet;
        } else if (mesh.name === "conservator") {
          tm.uniforms.uTempBottom.value = temps.topOil - 4;
          tm.uniforms.uTempTop.value = temps.topOil;
        } else {
          tm.uniforms.uTempBottom.value = temps.bottomOil;
          tm.uniforms.uTempTop.value = temps.topOil;
        }
        nextUniforms[entry.id] = tm.uniforms;
      } else if (thermalView) {
        mat = new THREE.MeshStandardMaterial({
          color: "#525b66",
          roughness: 0.65,
          metalness: 0.2,
        });
      } else {
        let baseMat: THREE.Material;
        if (mesh.name === "tank") {
          baseMat = cutaway ? materials.tankCutaway : materials.tankPaint;
        } else if (mesh.name === "radiator_bank" || mesh.name === "conservator") {
          baseMat = materials.radiatorPaint;
        } else if (mesh.name.startsWith("bushing_")) {
          baseMat = materials.porcelain;
        } else {
          baseMat = materials.tankPaint;
        }
        mat = baseMat.clone() as THREE.MeshStandardMaterial;
      }

      if (!entry.decorative) {
        const status = statuses[entry.id] ?? "NORMAL";
        const isSel = selectedPartId === entry.id;
        const isHov = hoveredPartId === entry.id;
        if (status === "CRITICAL") {
          mat.emissive.set("#dc2626");
          mat.emissiveIntensity = isSel ? 0.65 : 0.45;
        } else if (status === "WARNING") {
          mat.emissive.set("#d97706");
          mat.emissiveIntensity = isSel ? 0.55 : 0.32;
        } else if (isSel) {
          mat.emissive.set("#2dd4bf");
          mat.emissiveIntensity = 0.28;
        } else if (isHov) {
          mat.emissive.set("#94a3b8");
          mat.emissiveIntensity = 0.2;
        }

        if (selectedPartId !== null && !isSel && mesh.name !== "tank") {
          mat.transparent = true;
          mat.opacity = 0.45;
        }
        nextMats[entry.id] = mat;
      }
      mesh.material = mat;
    });

    partMaterialsRef.current = nextMats;
    thermalUniformsRef.current = nextUniforms;
  }, [sceneClone, nodeToEntry, statuses, selectedPartId, hoveredPartId, cutaway, thermalView, temps, tankBBox, materials]);

  // Pulse CRITICAL parts smoothly at 60 fps
  useFrame(({ clock }) => {
    const pulse = 0.3 + 0.5 * (0.5 + 0.5 * Math.sin(clock.elapsedTime * 5.0));
    for (const [partId, mat] of Object.entries(partMaterialsRef.current)) {
      if (statuses[partId] === "CRITICAL") {
        mat.emissiveIntensity = pulse;
      }
    }
  });

  // Build cloneOf bushing_hv_3 from bushing_06
  const cloneEntries = useMemo(
    () => partMap.parts.filter((p) => p.procedural && p.cloneOf),
    [partMap]
  );

  const cloneSourceMeshes = useMemo(() => {
    const out: Record<string, THREE.Mesh> = {};
    sceneClone.traverse((obj) => {
      const m = obj as THREE.Mesh;
      if (m.isMesh && m.name) out[m.name] = m;
    });
    return out;
  }, [sceneClone]);

  const registerProceduralObj = (partId: string, obj: THREE.Object3D | null) => {
    if (obj) {
      objectMapRef.current[partId] = obj;
    }
  };

  return (
    <group ref={rootRef}>
      <primitive
        object={sceneClone}
        onClick={(ev: { stopPropagation: () => void; object: THREE.Object3D }) => {
          const entry = nodeToEntry[ev.object.name];
          if (!entry || entry.decorative) return;
          ev.stopPropagation();
          onSelect(entry.id, ev.object);
        }}
        onPointerOver={(ev: { stopPropagation: () => void; object: THREE.Object3D }) => {
          const entry = nodeToEntry[ev.object.name];
          if (!entry || entry.decorative) return;
          ev.stopPropagation();
          onHover(entry.id);
          document.body.style.cursor = "pointer";
        }}
        onPointerOut={() => {
          onHover(null);
          document.body.style.cursor = "default";
        }}
      />

      {/* Procedural cloneOf entries (e.g. bushing_hv_3 cloning bushing_06) */}
      {tankBBox &&
        cloneEntries.map((entry) => {
          const src = entry.cloneOf ? cloneSourceMeshes[entry.cloneOf] : undefined;
          if (!src) return null;
          const worldOffset = entry.offsetFraction
            ? new THREE.Vector3(
                entry.offsetFraction[0] * tankBBox.size.x,
                entry.offsetFraction[1] * tankBBox.size.y,
                entry.offsetFraction[2] * tankBBox.size.z
              )
            : resolveTankFraction(tankBBox, entry.anchor);

          const status = statuses[entry.id] ?? "NORMAL";
          const isSel = selectedPartId === entry.id;
          const isHov = hoveredPartId === entry.id;
          const mat = (thermalView
            ? new THREE.MeshStandardMaterial({ color: "#525b66", roughness: 0.65, metalness: 0.2 })
            : materials.porcelain.clone());
          if (status === "CRITICAL") {
            mat.emissive.set("#dc2626");
            mat.emissiveIntensity = isSel ? 0.65 : 0.4;
          } else if (status === "WARNING") {
            mat.emissive.set("#d97706");
            mat.emissiveIntensity = isSel ? 0.55 : 0.3;
          } else if (isSel) {
            mat.emissive.set("#2dd4bf");
            mat.emissiveIntensity = 0.28;
          } else if (isHov) {
            mat.emissive.set("#94a3b8");
            mat.emissiveIntensity = 0.2;
          }
          if (selectedPartId !== null && !isSel) {
            mat.transparent = true;
            mat.opacity = 0.45;
          }

          return (
            <mesh
              key={entry.id}
              name={entry.id}
              geometry={src.geometry}
              material={mat}
              matrixAutoUpdate
              position={[
                src.position.x + worldOffset.x,
                src.position.y + worldOffset.y,
                src.position.z + worldOffset.z,
              ]}
              rotation={src.rotation}
              scale={src.scale}
              castShadow
              receiveShadow
              ref={(el) => registerProceduralObj(entry.id, el)}
              onClick={(ev) => {
                ev.stopPropagation();
                onSelect(entry.id, ev.object);
              }}
              onPointerOver={(ev) => {
                ev.stopPropagation();
                onHover(entry.id);
                document.body.style.cursor = "pointer";
              }}
              onPointerOut={() => {
                onHover(null);
                document.body.style.cursor = "default";
              }}
            />
          );
        })}

      {/* Procedural non-clone parts */}
      {tankBBox && (
        <ProceduralParts
          entries={partMap.parts}
          tankBBox={tankBBox}
          statuses={statuses}
          selectedPartId={selectedPartId}
          hoveredPartId={hoveredPartId}
          cutaway={cutaway}
          thermalView={thermalView}
          temps={temps}
          fanStage={fanStage}
          onSelect={onSelect}
          onHover={onHover}
          registerObject={registerProceduralObj}
        />
      )}
    </group>
  );
}

useGLTF.preload("/models/transformer.glb");
