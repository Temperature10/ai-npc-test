import { Suspense, useLayoutEffect, useMemo, useRef, useState, type RefObject } from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { Html, Sky } from "@react-three/drei";
import * as THREE from "three";

import { Character } from "./Character";
import { Island } from "./Island";
import { MotionTrack, type Pose } from "./motion";
import type { AgentFrame, MapPayload, WorldTick } from "../types";

import type { CameraMode, ViewAngles } from "../useGameControls";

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
        shadow-mapSize={[1024, 1024]}
        shadow-camera-left={-45}
        shadow-camera-right={45}
        shadow-camera-top={45}
        shadow-camera-bottom={-45}
      />
      <ambientLight intensity={0.28} />
    </>
  );
}

function Bubble({ text, color, speaker }: { text: string; color: string; speaker: string }) {
  if (!text) return null;
  return (
    <Html center distanceFactor={11} position={[0, 2.25, 0]} zIndexRange={[20, 0]} occlude={false}>
      <div className="speech-bubble" data-speaker={speaker} style={{ borderColor: color }}>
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

function SmoothActor({ pose, tick, actorRef, children }: {
  pose: Pose;
  tick: number;
  actorRef?: RefObject<THREE.Group>;
  children: React.ReactNode;
}) {
  const localRef = useRef<THREE.Group>(null);
  const group = actorRef ?? localRef;
  const track = useRef<MotionTrack | null>(null);
  const rendered = useRef<Pose>({ x: 0, z: 0, rot_y: 0 });
  const { x, z, rot_y } = pose;
  useLayoutEffect(() => {
    const next = { x, z, rot_y };
    const now = performance.now();
    if (!track.current) track.current = new MotionTrack(next, tick, now);
    else track.current.update(next, tick, now);
  }, [x, z, rot_y, tick]);
  useFrame(() => {
    if (!group.current || !track.current) return;
    track.current.sample(performance.now(), rendered.current);
    group.current.position.set(rendered.current.x, 0, rendered.current.z);
    group.current.rotation.y = rendered.current.rot_y;
  }, -2);
  return <group ref={group}>{children}</group>;
}

function CameraRig({ tick, map, mode, view, playerRef }: {
  tick: WorldTick | null;
  map: MapPayload | null;
  mode: CameraMode;
  view: RefObject<ViewAngles>;
  playerRef: RefObject<THREE.Group>;
}) {
  const { camera } = useThree();
  const look = useRef(new THREE.Vector3());
  const desired = useRef(new THREE.Vector3());
  const target = useRef(new THREE.Vector3());
  const chaseDistance = useRef(Infinity);

  /** Pull the chase camera in until it is over a walkable cell, so it never ends up inside a
   *  building - the player spawns right behind the agency, which is the worst case. */
  const clampBehind = (px: number, pz: number, dirX: number, dirZ: number, maxDistance: number) => {
    if (!map) return maxDistance;
    for (let distance = 1.6; distance <= maxDistance; distance += 0.4) {
      const x = px + dirX * distance;
      const z = pz + dirZ * distance;
      const gx = Math.round((x - 1) / 2) + 15;
      const gz = Math.round((z - 1) / 2) + 15;
      const blocked = map.grid[gz]?.[gx] !== 0;
      if (blocked) return Math.max(1.2, distance - 0.4);
    }
    return maxDistance;
  };

  useFrame((_, delta) => {
    if (!tick) return;
    if (mode === "sandbox") {
      desired.current.set(0, 46, 34);
      target.current.set(0, 0, 0);
    } else if (mode === "theatre") {
      desired.current.set(-6, 6.5, 8);
      target.current.set(-13, 1.1, -1);
    } else {
      const { yaw, pitch } = view.current!;
      const dirX = -Math.sin(yaw);
      const dirZ = Math.cos(yaw);
      const player = playerRef.current?.position ?? tick.player;
      look.current.set(player.x, 1.1, player.z);
      const clearance = clampBehind(look.current.x, look.current.z, dirX, dirZ, 7.4 * Math.cos(pitch));
      // Retract before a wall immediately, ease back out when a clear sightline opens.
      const distance = Math.min(clearance, chaseDistance.current + delta * 8);
      chaseDistance.current = distance;
      camera.position.set(look.current.x + dirX * distance, look.current.y + 7.4 * Math.sin(pitch),
                          look.current.z + dirZ * distance);
      camera.lookAt(look.current);
      return;
    }
    chaseDistance.current = Infinity;
    camera.position.lerp(desired.current, Math.min(1, delta * 3.2));
    look.current.lerp(target.current, Math.min(1, delta * 5));
    camera.lookAt(look.current);
  }, -1);
  return null;
}

function RenderResolution({ onChange }: { onChange: (ratio: number) => void }) {
  const windowStats = useRef({ seconds: 0, frames: 0 });
  useFrame(({ viewport }, delta) => {
    const stats = windowStats.current;
    if (document.hidden) {
      stats.seconds = stats.frames = 0;
      return;
    }
    stats.seconds += delta;
    stats.frames++;
    if (stats.seconds < 2) return;
    const fps = stats.frames / stats.seconds;
    stats.seconds = stats.frames = 0;
    const max = Math.min(window.devicePixelRatio || 1, 1.5);
    const min = Math.min(0.75, max);
    const next = fps < 30 ? Math.max(min, viewport.dpr - 0.25)
      : fps > 56 ? Math.min(max, viewport.dpr + 0.125) : viewport.dpr;
    if (next !== viewport.dpr) onChange(next);
  });
  return null;
}

export function Scene({ tick, map, cameraMode, view }: {
  tick: WorldTick | null;
  map: MapPayload | null;
  cameraMode: CameraMode;
  view: RefObject<ViewAngles>;
}) {
  const playerRef = useRef<THREE.Group>(null);
  const [pixelRatio, setPixelRatio] = useState(() => Math.min(window.devicePixelRatio || 1, 1.5));
  return (
    <Canvas shadows camera={{ position: [2, 6, 14], fov: 52 }} dpr={pixelRatio}>
      <RenderResolution onChange={setPixelRatio} />
      <color attach="background" args={["#8fd3f4"]} />
      <fog attach="fog" args={["#bfe6ff", 60, 150]} />
      <Sky sunPosition={[24, 18, 16]} turbidity={3} rayleigh={0.5} />
      <Lighting />
      <Suspense fallback={null}>
        {map && <Island landmarks={map.landmarks} />}
        {tick?.agents.map((agent) => (
          <SmoothActor key={agent.id} tick={tick.tick} pose={agent}>
            <Character
              id={agent.id}
              anim={agent.anim}
              color={agent.color}
              height={HEIGHTS[agent.id] ?? DEFAULT_HEIGHT}
            />
            <NameTag agent={agent} />
            <Bubble text={agent.bubble_text} color={agent.color} speaker={agent.id} />
          </SmoothActor>
        ))}
        {tick && (
          <SmoothActor actorRef={playerRef} tick={tick.tick} pose={tick.player}>
            <Character id="player" anim={tick.player.moving ? (tick.player.sprinting ? "run" : "walk") : "idle"} color="#4FC3F7" height={1.5} />
          </SmoothActor>
        )}
        {tick?.agents
          .filter((agent) => agent.point_target_pos)
          .map((agent) => (
            <PointBeam key={`beam-${agent.id}`} from={[agent.x, agent.z]} to={agent.point_target_pos!} />
          ))}
      </Suspense>
      <CameraRig tick={tick} map={map} mode={cameraMode} view={view} playerRef={playerRef} />
    </Canvas>
  );
}
