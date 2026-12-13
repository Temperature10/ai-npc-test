import { useRef } from "react";
import { useFrame } from "@react-three/fiber";
import * as THREE from "three";

/** Stand-in for characters without a .glb yet (pompom, bangboo, the player): chibi proportions,
 *  spring gait, and the same animation vocabulary as the rigged models. */
export function ProceduralChibi({ anim, color, height }: { anim: string; color: string; height: number }) {
  const group = useRef<THREE.Group>(null);
  const legL = useRef<THREE.Mesh>(null);
  const legR = useRef<THREE.Mesh>(null);
  const armL = useRef<THREE.Mesh>(null);
  const armR = useRef<THREE.Mesh>(null);
  const head = useRef<THREE.Group>(null);
  const clock = useRef(0);

  const unit = height / 1.5;
  const headRadius = 0.3 * unit;
  const bodyHeight = 0.42 * unit;
  const legHeight = 0.34 * unit;
  const bodyY = legHeight + bodyHeight / 2;
  const headY = legHeight + bodyHeight + headRadius * 0.82;

  useFrame((_, delta) => {
    clock.current += delta;
    const t = clock.current;
    const moving = anim === "walk" || anim === "run";
    const speed = anim === "run" ? 11 : 6;
    const swing = moving ? Math.sin(t * speed) * (anim === "run" ? 0.9 : 0.55) : 0;
    if (legL.current) legL.current.rotation.x = swing;
    if (legR.current) legR.current.rotation.x = -swing;
    if (armL.current) armL.current.rotation.x = -swing * 0.8;
    if (armR.current) armR.current.rotation.x = swing * 0.8;
    if (group.current) {
      const hop = moving ? Math.abs(Math.sin(t * speed)) * 0.05 * unit : Math.sin(t * 1.6) * 0.012 * unit;
      group.current.position.y = anim === "sit" ? -legHeight * 0.55 : hop;
      group.current.scale.y = moving ? 1 - Math.abs(Math.sin(t * speed)) * 0.03 : 1;
    }
    if (head.current) {
      head.current.rotation.y = anim === "talk" ? Math.sin(t * 3.2) * 0.18 : Math.sin(t * 0.7) * 0.06;
      head.current.rotation.x = anim === "talk" ? Math.sin(t * 5.1) * 0.07 : 0;
    }
  });

  return (
    <group ref={group}>
      <mesh ref={legL} position={[-0.11 * unit, legHeight, 0]} castShadow>
        <capsuleGeometry args={[0.07 * unit, legHeight * 0.7, 4, 10]} />
        <meshStandardMaterial color="#3d4a63" />
      </mesh>
      <mesh ref={legR} position={[0.11 * unit, legHeight, 0]} castShadow>
        <capsuleGeometry args={[0.07 * unit, legHeight * 0.7, 4, 10]} />
        <meshStandardMaterial color="#3d4a63" />
      </mesh>
      <mesh position={[0, bodyY, 0]} castShadow>
        <capsuleGeometry args={[0.2 * unit, bodyHeight * 0.6, 6, 14]} />
        <meshStandardMaterial color={color} roughness={0.55} />
      </mesh>
      <mesh ref={armL} position={[-0.26 * unit, bodyY + 0.1 * unit, 0]} castShadow>
        <capsuleGeometry args={[0.055 * unit, bodyHeight * 0.5, 4, 10]} />
        <meshStandardMaterial color={color} roughness={0.55} />
      </mesh>
      <mesh ref={armR} position={[0.26 * unit, bodyY + 0.1 * unit, 0]} castShadow>
        <capsuleGeometry args={[0.055 * unit, bodyHeight * 0.5, 4, 10]} />
        <meshStandardMaterial color={color} roughness={0.55} />
      </mesh>
      <group ref={head} position={[0, headY, 0]}>
        <mesh castShadow>
          <sphereGeometry args={[headRadius, 24, 20]} />
          <meshStandardMaterial color="#f7ddc3" roughness={0.6} />
        </mesh>
        <mesh position={[0, headRadius * 0.55, 0]} castShadow>
          <sphereGeometry args={[headRadius * 0.96, 20, 16, 0, Math.PI * 2, 0, Math.PI / 2]} />
          <meshStandardMaterial color={color} roughness={0.5} />
        </mesh>
        <mesh position={[-headRadius * 0.34, headRadius * 0.05, headRadius * 0.84]}>
          <sphereGeometry args={[headRadius * 0.11, 12, 10]} />
          <meshBasicMaterial color="#2a2f3a" />
        </mesh>
        <mesh position={[headRadius * 0.34, headRadius * 0.05, headRadius * 0.84]}>
          <sphereGeometry args={[headRadius * 0.11, 12, 10]} />
          <meshBasicMaterial color="#2a2f3a" />
        </mesh>
      </group>
      <mesh position={[0, 0.02, 0]} rotation={[-Math.PI / 2, 0, 0]}>
        <circleGeometry args={[0.3 * unit, 24]} />
        <meshBasicMaterial color={color} transparent opacity={0.22} />
      </mesh>
    </group>
  );
}
