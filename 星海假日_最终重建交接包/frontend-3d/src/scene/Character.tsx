import { useEffect, useMemo, useRef, useState } from "react";
import { useFrame, useGraph } from "@react-three/fiber";
import { useGLTF } from "@react-three/drei";
import { SkeletonUtils } from "three-stdlib";
import * as THREE from "three";

import { ProceduralChibi } from "./ProceduralChibi";

const MODEL_BASE = "/3d/assets/models/characters";
const RIGGED = new Set(["zhongli", "hutao", "herta", "nicole", "aventurine"]);

/**
 * L22: every rig ships `Running` as animations[0] and none of them has an `Idle` clip, so an
 * idle character must never fall back to clip 0 - the whole town would sprint on the spot.
 * Idle holds a calm pose with a programmatic breathing bob; `Stand_and_Chat` covers talking.
 */
const CLIP_PREFERENCE: Record<string, string[]> = {
  idle: ["Stand_and_Chat"],
  talk: ["Stand_and_Chat"],
  point: ["Stand_and_Chat"],
  walk: ["Walking"],
  run: ["Running"],
  sit: ["Sit_Cross_Legged", "Sitting_Answering_Questions"],
};
const IDLE_CLIP_SPEED = 0.35;

function pickClip(actions: Record<string, THREE.AnimationAction>, anim: string): THREE.AnimationAction | null {
  const wanted = CLIP_PREFERENCE[anim] ?? CLIP_PREFERENCE.idle;
  const lowered = new Map(Object.keys(actions).map((name) => [name.toLowerCase(), name]));
  for (const candidate of wanted) {
    const match = lowered.get(candidate.toLowerCase());
    if (match) return actions[match];
  }
  return null;
}

function RiggedCharacter({ id, anim, height, color }: {
  id: string;
  anim: string;
  height: number;
  color: string;
}) {
  const url = `${MODEL_BASE}/${id}.glb`;
  const gltf = useGLTF(url);
  const cloned = useMemo(() => SkeletonUtils.clone(gltf.scene), [gltf.scene]);
  const { nodes } = useGraph(cloned);
  const group = useRef<THREE.Group>(null);
  const mixer = useMemo(() => new THREE.AnimationMixer(cloned), [cloned]);
  const actions = useMemo(() => {
    const map: Record<string, THREE.AnimationAction> = {};
    for (const clip of gltf.animations) map[clip.name] = mixer.clipAction(clip, cloned);
    return map;
  }, [gltf.animations, mixer, cloned]);
  const current = useRef<THREE.AnimationAction | null>(null);
  const bob = useRef(0);

  const normalized = useMemo(() => {
    // Box3 auto-grounding + height normalisation (L13). The world matrices must be refreshed
    // first: these rigs carry a 0.01 scale on the Armature, and measuring a stale matrix makes
    // the model come out ~100x too large.
    cloned.updateMatrixWorld(true);
    const box = new THREE.Box3().setFromObject(cloned);
    const size = new THREE.Vector3();
    box.getSize(size);
    const scale = size.y > 0 ? height / size.y : 1;
    cloned.scale.setScalar(scale);
    cloned.updateMatrixWorld(true);
    const scaled = new THREE.Box3().setFromObject(cloned);
    cloned.position.y -= scaled.min.y;
    cloned.traverse((child) => {
      const mesh = child as THREE.Mesh;
      if (mesh.isMesh) {
        mesh.castShadow = true;
        mesh.frustumCulled = false;
      }
    });
    return cloned;
  }, [cloned, height, nodes]);

  useEffect(() => {
    const next = pickClip(actions, anim);
    if (!next) {
      current.current?.fadeOut(0.25);
      current.current = null;
      return;
    }
    if (current.current === next) return;
    next.reset().setEffectiveWeight(1).fadeIn(0.25).play();
    next.timeScale = anim === "idle" ? IDLE_CLIP_SPEED : 1;
    current.current?.fadeOut(0.25);
    current.current = next;
  }, [actions, anim]);

  useFrame((_, delta) => {
    mixer.update(delta);
    if (!group.current) return;
    if (anim === "idle" || anim === "talk" || anim === "point") {
      bob.current += delta;
      group.current.position.y = Math.sin(bob.current * 1.6) * 0.012;
    } else {
      group.current.position.y = 0;
    }
  });

  useEffect(() => () => void mixer.stopAllAction(), [mixer]);

  return (
    <group ref={group}>
      <primitive object={normalized} />
      <mesh position={[0, 0.02, 0]} rotation={[-Math.PI / 2, 0, 0]}>
        <circleGeometry args={[height * 0.32, 24]} />
        <meshBasicMaterial color={color} transparent opacity={0.22} />
      </mesh>
    </group>
  );
}

/** Which ids actually have a rig. Written by scripts/build_assets.py; drop a same-named .glb in
 *  the folder, regenerate the manifest, and the procedural stand-in is replaced on reload. */
let manifestPromise: Promise<Set<string>> | null = null;
function loadManifest(): Promise<Set<string>> {
  manifestPromise ??= fetch(`${MODEL_BASE}/manifest.json`)
    .then((response) => (response.ok ? response.json() : { characters: [...RIGGED] }))
    .then((data: { characters?: string[] }) => new Set(data.characters ?? [...RIGGED]))
    .catch(() => new Set(RIGGED));
  return manifestPromise;
}

export function Character({ id, anim, color, height }: {
  id: string;
  anim: string;
  color: string;
  height: number;
}) {
  const [hasModel, setHasModel] = useState(RIGGED.has(id));

  useEffect(() => {
    let cancelled = false;
    void loadManifest().then((available) => {
      if (!cancelled) setHasModel(available.has(id));
    });
    return () => {
      cancelled = true;
    };
  }, [id]);

  if (!hasModel) return <ProceduralChibi anim={anim} color={color} height={height} />;
  return <RiggedCharacter id={id} anim={anim} color={color} height={height} />;
}

for (const id of RIGGED) useGLTF.preload(`${MODEL_BASE}/${id}.glb`);
