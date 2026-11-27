import { ContactShadows } from "@react-three/drei";
import { useMemo } from "react";

interface SubstationGroundProps {
  onSelectSite?: () => void;
}

export function SubstationGround({ onSelectSite }: SubstationGroundProps) {
  const fencePosts = useMemo(() => {
    const posts: Array<[number, number, number]> = [];
    const half = 1.65;
    const steps = 4;
    for (let i = -steps; i <= steps; i++) {
      const p = (i / steps) * half;
      posts.push([p, 0.22, -half]);
      posts.push([p, 0.22, half]);
      if (i !== -steps && i !== steps) {
        posts.push([-half, 0.22, p]);
        posts.push([half, 0.22, p]);
      }
    }
    return posts;
  }, []);

  return (
    <group name="substation-ground">
      {/* Gravel yard */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.004, 0]} receiveShadow>
        <planeGeometry args={[18, 18]} />
        <meshStandardMaterial color="#1a1f24" roughness={0.95} metalness={0.05} />
      </mesh>

      {/* Concrete transformer plinth */}
      <mesh
        position={[-0.03, 0.01, 0]}
        receiveShadow
        onClick={(e) => {
          e.stopPropagation();
          onSelectSite?.();
        }}
      >
        <boxGeometry args={[1.65, 0.025, 1.15]} />
        <meshStandardMaterial color="#343b42" roughness={0.85} metalness={0.08} />
      </mesh>

      {/* Low perimeter fence posts */}
      {fencePosts.map((pos, idx) => (
        <mesh key={idx} position={pos} castShadow>
          <cylinderGeometry args={[0.012, 0.012, 0.44, 6]} />
          <meshStandardMaterial color="#4a535c" roughness={0.6} metalness={0.7} />
        </mesh>
      ))}

      {/* Perimeter top & mid rails */}
      {[0.4, 0.22].map((y, idx) => (
        <group key={idx}>
          <mesh position={[0, y, -1.65]}>
            <boxGeometry args={[3.3, 0.012, 0.012]} />
            <meshStandardMaterial color="#4a535c" roughness={0.6} metalness={0.7} />
          </mesh>
          <mesh position={[0, y, 1.65]}>
            <boxGeometry args={[3.3, 0.012, 0.012]} />
            <meshStandardMaterial color="#4a535c" roughness={0.6} metalness={0.7} />
          </mesh>
          <mesh position={[-1.65, y, 0]}>
            <boxGeometry args={[0.012, 0.012, 3.3]} />
            <meshStandardMaterial color="#4a535c" roughness={0.6} metalness={0.7} />
          </mesh>
          <mesh position={[1.65, y, 0]}>
            <boxGeometry args={[0.012, 0.012, 3.3]} />
            <meshStandardMaterial color="#4a535c" roughness={0.6} metalness={0.7} />
          </mesh>
        </group>
      ))}

      <ContactShadows
        position={[0, 0.002, 0]}
        opacity={0.45}
        scale={4.5}
        blur={2.1}
        far={2.2}
      />
    </group>
  );
}
