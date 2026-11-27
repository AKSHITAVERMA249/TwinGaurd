import { CameraControls, Environment, Lightformer } from "@react-three/drei";
import { Canvas } from "@react-three/fiber";
import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { useTwinStream } from "../store/useTwinStream";
import type { PartMapFile, PartStatus } from "../types/twin";
import { CalloutTags } from "./CalloutTags";
import type { ResolvedBBox } from "./ProceduralParts";
import { SubstationGround } from "./SubstationGround";
import { TransformerModel } from "./TransformerModel";

interface TwinCanvasProps {
  partMap: PartMapFile;
}

const OVERVIEW_POS: [number, number, number] = [1.85, 1.35, 2.05];
const OVERVIEW_TARGET: [number, number, number] = [-0.02, 0.55, 0.0];

export function TwinCanvas({ partMap }: TwinCanvasProps) {
  const {
    displayMessage: message,
    selectedPartId,
    hoveredPartId,
    cutaway,
    thermalView,
    showTags,
    isStale,
    setSelectedPart,
    setHoveredPart,
  } = useTwinStream();

  const controlsRef = useRef<CameraControls>(null);
  const objectMapRef = useRef<Record<string, THREE.Object3D>>({});
  const [tankBBox, setTankBBox] = useState<ResolvedBBox | null>(null);

  const statuses: Record<string, PartStatus> = {};
  if (message) {
    for (const [id, p] of Object.entries(message.parts)) {
      statuses[id] = p.status;
    }
  }

  const fanStage = message?.parts.fans?.readings.fan_stage?.value ?? 0;
  const temps = {
    topOil: message?.parts.tank?.readings.top_oil_temp?.value ?? 58,
    radInlet: message?.parts.radiator_bank?.readings.radiator_inlet_temp?.value ?? 56,
    radOutlet: message?.parts.radiator_bank?.readings.radiator_outlet_temp?.value ?? 42,
    bottomOil: message?.parts.radiator_bank?.readings.radiator_outlet_temp?.value ?? 42,
    hotspot: message?.parts.winding_hv?.readings.hotspot_temp?.value ?? 68,
    windingLv: message?.parts.winding_lv?.readings.winding_lv_temp?.value ?? 64,
  };

  const focusPart = useCallback((partId: string | null) => {
    const ctrl = controlsRef.current;
    if (!ctrl) return;
    if (!partId) {
      ctrl.setLookAt(...OVERVIEW_POS, ...OVERVIEW_TARGET, true);
      return;
    }
    const obj = objectMapRef.current[partId];
    if (obj) {
      const box = new THREE.Box3().setFromObject(obj);
      const center = new THREE.Vector3();
      const size = new THREE.Vector3();
      box.getCenter(center);
      box.getSize(size);
      const radius = Math.max(0.28, size.length() * 1.15);
      ctrl.setLookAt(
        center.x + radius * 0.9,
        center.y + radius * 0.55,
        center.z + radius * 1.05,
        center.x,
        center.y,
        center.z,
        true
      );
    }
  }, []);

  useEffect(() => {
    focusPart(selectedPartId);
  }, [selectedPartId, focusPart]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setSelectedPart(null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [setSelectedPart]);

  const handleRegistryReady = useCallback(
    (objects: Record<string, THREE.Object3D>, bbox: ResolvedBBox) => {
      objectMapRef.current = objects;
      setTankBBox(bbox);
    },
    []
  );

  return (
    <div className="tg-canvas-wrap">
      <Canvas
        shadows
        dpr={[1, 2]}
        camera={{ position: OVERVIEW_POS, fov: 38, near: 0.02, far: 40 }}
        onPointerMissed={() => setSelectedPart(null)}
      >
        <color attach="background" args={["#0e1216"]} />
        <fog attach="fog" args={["#0e1216", 6.5, 16]} />

        <ambientLight intensity={0.4} />
        <directionalLight
          position={[3.5, 5.2, 3.0]}
          intensity={1.65}
          castShadow
          shadow-mapSize-width={1024}
          shadow-mapSize-height={1024}
          shadow-camera-near={0.5}
          shadow-camera-far={15}
          shadow-camera-left={-2.5}
          shadow-camera-right={2.5}
          shadow-camera-top={2.5}
          shadow-camera-bottom={-2.5}
          shadow-bias={-0.0004}
        />
        <directionalLight position={[-3.0, 2.5, -2.5]} intensity={0.45} color="#cbd5e1" />

        {/* 100% offline Lightformer environment (zero remote HDR/CDN assets) */}
        <Environment resolution={128}>
          <Lightformer form="rect" intensity={1.8} position={[0, 5, 0]} rotation={[Math.PI / 2, 0, 0]} scale={[8, 8, 1]} color="#e2e8f0" />
          <Lightformer form="rect" intensity={1.1} position={[4, 2, 3]} rotation={[0, -Math.PI / 4, 0]} scale={[4, 3, 1]} color="#cbd5e1" />
          <Lightformer form="rect" intensity={0.8} position={[-4, 2, -2]} rotation={[0, Math.PI / 3, 0]} scale={[4, 3, 1]} color="#94a3b8" />
        </Environment>

        <Suspense fallback={null}>
          <TransformerModel
            partMap={partMap}
            statuses={statuses}
            selectedPartId={selectedPartId}
            hoveredPartId={hoveredPartId}
            cutaway={cutaway}
            thermalView={thermalView}
            temps={temps}
            fanStage={fanStage}
            onSelect={(id, obj) => {
              objectMapRef.current[id] = obj;
              setSelectedPart(id);
            }}
            onHover={setHoveredPart}
            onRegistryReady={handleRegistryReady}
          />
          {message && (
            <CalloutTags
              partMapEntries={partMap.parts}
              partsData={message.parts}
              objectMap={objectMapRef.current}
              tankBBox={tankBBox}
              selectedPartId={selectedPartId}
              hoveredPartId={hoveredPartId}
              cutaway={cutaway}
              showTags={showTags}
              isStale={isStale}
              onSelect={(id) => setSelectedPart(id)}
            />
          )}
        </Suspense>

        <SubstationGround onSelectSite={() => setSelectedPart("site")} />

        <CameraControls
          ref={controlsRef}
          makeDefault
          minDistance={0.45}
          maxDistance={6.5}
          maxPolarAngle={Math.PI * 0.48}
        />
      </Canvas>
    </div>
  );
}
