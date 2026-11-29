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
import { applyStatusTint, createThermalMaterial, type ThermalUniforms } from "./thermalMaterial";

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

  // Pre-allocate per-mesh materials once to prevent WebGL material leaks on tick updates
  const meshMaterialPool = useMemo(() => {
    const pool = new Map<
      THREE.Mesh,
      {
        stdMat: THREE.MeshStandardMaterial;
        thermalMat?: THREE.MeshStandardMaterial;
        thermalUniforms?: ThermalUniforms;
        neutralMat: THREE.MeshStandardMaterial;
      }
    >();

    sceneClone.traverse((obj) => {
      const mesh = obj as THREE.Mesh;
      if (!mesh.isMesh) return;
      const isThermalPart =
        mesh.name === "tank" || mesh.name === "radiator_bank" || mesh.name === "conservator";

      let baseMat: THREE.Material = materials.tankPaint;
      if (mesh.name === "radiator_bank" || mesh.name === "conservator") {
        baseMat = materials.radiatorPaint;
      } else if (mesh.name.startsWith("bushing_")) {
        baseMat = materials.porcelain;
      }

      const stdMat = baseMat.clone() as THREE.MeshStandardMaterial;
      const neutralMat = new THREE.MeshStandardMaterial({
        color: "#525b66",
        roughness: 0.65,
        metalness: 0.2,
      });

      if (isThermalPart) {
        const tm = createThermalMaterial("#4a5752", 0.56, 0.3);
        pool.set(mesh, {
          stdMat,
          thermalMat: tm.material,
          thermalUniforms: tm.uniforms,
          neutralMat,
        });
      } else {
        pool.set(mesh, { stdMat, neutralMat });
      }
    });
    return pool;
  }, [sceneClone, materials]);

  const clonePorcelainMat = useMemo(() => materials.porcelain.clone(), [materials]);
  const cloneNeutralMat = useMemo(
    () => new THREE.MeshStandardMaterial({ color: "#525b66", roughness: 0.65, metalness: 0.2 }),
    []
  );

  useEffect(() => {
    return () => {
      for (const entry of meshMaterialPool.values()) {
        entry.stdMat.dispose();
        entry.thermalMat?.dispose();
        entry.neutralMat.dispose();
      }
      clonePorcelainMat.dispose();
      cloneNeutralMat.dispose();
      materials.tankPaint.dispose();
      materials.tankCutaway.dispose();
      materials.radiatorPaint.dispose();
      materials.porcelain.dispose();
    };
  }, [meshMaterialPool, clonePorcelainMat, cloneNeutralMat, materials]);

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

  // Update per-part materials, cutaway transparency, thermal uniforms, and status tints in place
  useEffect(() => {
    const nextMats: Record<string, THREE.MeshStandardMaterial> = {};
    const nextUniforms: Record<string, ThermalUniforms> = {};

    sceneClone.traverse((obj) => {
      const mesh = obj as THREE.Mesh;
      if (!mesh.isMesh) return;
      const entry = nodeToEntry[mesh.name];
      const pooled = meshMaterialPool.get(mesh);
      if (!entry || !pooled) return;

      const isTankCutaway = mesh.name === "tank" && cutaway;
      let mat: THREE.MeshStandardMaterial;

      if (thermalView && pooled.thermalMat && pooled.thermalUniforms) {
        mat = pooled.thermalMat;
        pooled.thermalUniforms.uThermalActive.value = 1;
        pooled.thermalUniforms.uMinY.value = tankBBox?.min.y ?? 0;
        pooled.thermalUniforms.uMaxY.value = tankBBox?.max.y ?? 1.2;
        if (mesh.name === "radiator_bank") {
          pooled.thermalUniforms.uTempBottom.value = temps.radOutlet;
          pooled.thermalUniforms.uTempTop.value = temps.radInlet;
        } else if (mesh.name === "conservator") {
          pooled.thermalUniforms.uTempBottom.value = temps.topOil - 4;
          pooled.thermalUniforms.uTempTop.value = temps.topOil;
        } else {
          pooled.thermalUniforms.uTempBottom.value = temps.bottomOil;
          pooled.thermalUniforms.uTempTop.value = temps.topOil;
        }
        nextUniforms[entry.id] = pooled.thermalUniforms;
      } else if (thermalView) {
        mat = pooled.neutralMat;
      } else {
        mat = pooled.stdMat;
      }

      if (isTankCutaway) {
        mat.transparent = true;
        mat.opacity = 0.18;
        mat.depthWrite = false;
      } else if (mesh.name === "tank") {
        mat.transparent = false;
        mat.opacity = 1.0;
        mat.depthWrite = true;
      }

      if (!entry.decorative) {
        const status = statuses[entry.id] ?? "NORMAL";
        const isSel = selectedPartId === entry.id;
        const isHov = hoveredPartId === entry.id;
        const dimmed = selectedPartId !== null && !isSel && mesh.name !== "tank";
        applyStatusTint(mat, status, isSel, isHov, dimmed, mesh.name === "tank");
        nextMats[entry.id] = mat;
      }
      mesh.material = mat;
    });

    partMaterialsRef.current = nextMats;
    thermalUniformsRef.current = nextUniforms;
  }, [sceneClone, nodeToEntry, meshMaterialPool, statuses, selectedPartId, hoveredPartId, cutaway, thermalView, temps, tankBBox]);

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
          const mat = thermalView ? cloneNeutralMat : clonePorcelainMat;
          applyStatusTint(mat, status, isSel, isHov, selectedPartId !== null && !isSel);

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
