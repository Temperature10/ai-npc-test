import { Suspense, useMemo, useRef } from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { Html, Sky } from "@react-three/drei";
import * as THREE from "three";

import { Character } from "./Character";
import { Island } from "./Island";
import type { AgentFrame, MapPayload, WorldTick } from "../types";

const HEIGHTS: Record<string, number> = { bangboo: 1.0 };
const DEFAULT_HEIGHT = 1.5;

function Lighting() {
  return (
    <>
      <hemisphereLight args={["#bfe3ff", "#f3e2c0", 0.85]} />
      <directionalLight
        position={[24, 32, 16]}
        intensity={1.5}
        castShadow
        shadow-mapSize={[2048, 2048]}
        shadow-camera-left={-45}
        shadow-camera-right={45}
        shadow-camera-top={45}
        shadow-camera-bottom={-45}
      />
      <ambientLight intensity={0.28} />
    </>
  );
}

function Bubble({ text, color }: { text: string; color: string }) {
  if (!text) return null;
  return (
    <Html center distanceFactor={11} position={[0, 2.25, 0]} zIndexRange={[20, 0]} occlude={false}>
      <div className="speech-bubble" style={{ borderColor: color }}>
        {text}
      </div>
    </Html>
  );
}

function NameTag({ agent }: { agent: AgentFrame }) {
  return (
    <Html center distanceFactor={13} position={[0, 1.85, 0]} zIndexRange={[10, 0]} occlude={false}>
      <div className="name-tag" style={{ borderColor: agent.color }}>
        <span style={{ color: agent.color }}>●</span> {agent.name}
        <em>{agent.status_badge}</em>
      </div>
    </Html>
  );
}

function PointBeam({ from, to }: { from: [number, number]; to: { x: number; z: number } }) {
  const ring = useRef<THREE.Mesh>(null);
  useFrame(({ clock }) => {
    if (!ring.current) return;
    const pulse = 1 + Math.sin(clock.elapsedTime * 4) * 0.12;
    ring.current.scale.setScalar(pulse);
  });
  const mid = useMemo(() => new THREE.Vector3((from[0] + to.x) / 2, 1.1, (from[1] + to.z) / 2), [from, to]);
  const length = useMemo(() => Math.hypot(to.x - from[0], to.z - from[1]), [from, to]);
  const angle = useMemo(() => Math.atan2(to.x - from[0], to.z - from[1]), [from, to]);
  return (
    <group>
      <mesh position={mid} rotation={[Math.PI / 2, 0, -angle]}>
        <cylinderGeometry args={[0.035, 0.035, length, 8]} />
        <meshBasicMaterial color="#E6C35C" transparent opacity={0.5} />
      </mesh>
      <mesh ref={ring} position={[to.x, 0.08, to.z]} rotation={[-Math.PI / 2, 0, 0]}>
        <ringGeometry args={[1.0, 1.35, 32]} />
        <meshBasicMaterial color="#E6C35C" transparent opacity={0.8} side={THREE.DoubleSide} />
      </mesh>
    </group>
  );
}

function SmoothActor({ target, children }: { target: [number, number, number]; children: React.ReactNode }) {
  const group = useRef<THREE.Group>(null);
  useFrame((_, delta) => {
    if (!group.current) return;
    const lerp = Math.min(1, delta * 9);
    group.current.position.x += (target[0] - group.current.position.x) * lerp;
    group.current.position.z += (target[2] - group.current.position.z) * lerp;
    let diff = target[1] - group.current.rotation.y;
    while (diff > Math.PI) diff -= Math.PI * 2;
    while (diff < -Math.PI) diff += Math.PI * 2;
    group.current.rotation.y += diff * Math.min(1, delta * 10);
  });
  return <group ref={group}>{children}</group>;
}

function CameraRig({ tick, map, mode }: {
  tick: WorldTick | null;
  map: MapPayload | null;
  mode: "follow" | "sandbox" | "theatre";
}) {
  const { camera } = useThree();
  const look = useRef(new THREE.Vector3());

  /** Pull the chase camera in until it is over a walkable cell, so it never ends up inside a
   *  building - the player spawns right behind the agency, which is the worst case. */
  const clampBehind = (px: number, pz: number, dirX: number, dirZ: number, maxDistance: number) => {
    if (!map) return maxDistance;
    for (let distance = maxDistance; distance >= 1.6; distance -= 0.4) {
      const x = px + dirX * distance;
      const z = pz + dirZ * distance;
      const gx = Math.round((x - 1) / 2) + 15;
      const gz = Math.round((z - 1) / 2) + 15;
      const blocked = map.grid[gz]?.[gx] !== 0;
      if (!blocked) return distance;
    }
    return 1.6;
  };

  useFrame((_, delta) => {
    if (!tick) return;
    const player = tick.player;
    let desired: THREE.Vector3;
    let target: THREE.Vector3;
    if (mode === "sandbox") {
      desired = new THREE.Vector3(player.x * 0.2, 46, player.z * 0.2 + 34);
      target = new THREE.Vector3(0, 0, 0);
    } else if (mode === "theatre") {
      desired = new THREE.Vector3(-13 + 7, 6.5, -1 + 9);
      target = new THREE.Vector3(-13, 1.1, -1);
    } else {
      const dirX = -Math.sin(player.rot_y);
      const dirZ = -Math.cos(player.rot_y);
      const distance = clampBehind(player.x, player.z, dirX, dirZ, 6.6);
      desired = new THREE.Vector3(
        player.x + dirX * distance,
        4.4 + (6.6 - distance) * 0.55,
        player.z + dirZ * distance,
      );
      target = new THREE.Vector3(player.x, 1.1, player.z);
    }
    camera.position.lerp(desired, Math.min(1, delta * 3.2));
    look.current.lerp(target, Math.min(1, delta * 5));
    camera.lookAt(look.current);
  });
  return null;
}

export function Scene({ tick, map, cameraMode }: {
  tick: WorldTick | null;
  map: MapPayload | null;
  cameraMode: "follow" | "sandbox" | "theatre";
}) {
  return (
    <Canvas shadows camera={{ position: [2, 6, 14], fov: 52 }} dpr={[1, 1.8]}>
      <color attach="background" args={["#8fd3f4"]} />
      <fog attach="fog" args={["#bfe6ff", 60, 150]} />
      <Sky sunPosition={[24, 18, 16]} turbidity={3} rayleigh={0.5} />
      <Lighting />
      <Suspense fallback={null}>
        {map && <Island landmarks={map.landmarks} />}
        {tick?.agents.map((agent) => (
          <SmoothActor key={agent.id} target={[agent.x, agent.rot_y, agent.z]}>
            <Character
              id={agent.id}
              anim={agent.anim}
              color={agent.color}
              height={HEIGHTS[agent.id] ?? DEFAULT_HEIGHT}
            />
            <NameTag agent={agent} />
            <Bubble text={agent.bubble_text} color={agent.color} />
          </SmoothActor>
        ))}
        {tick && (
          <SmoothActor target={[tick.player.x, tick.player.rot_y, tick.player.z]}>
            <Character id="player" anim={tick.player.moving ? "walk" : "idle"} color="#4FC3F7" height={1.5} />
          </SmoothActor>
        )}
        {tick?.agents
          .filter((agent) => agent.point_target_pos)
          .map((agent) => (
            <PointBeam key={`beam-${agent.id}`} from={[agent.x, agent.z]} to={agent.point_target_pos!} />
          ))}
      </Suspense>
      <CameraRig tick={tick} map={map} mode={cameraMode} />
    </Canvas>
  );
}
