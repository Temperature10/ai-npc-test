import { useEffect, useMemo, useRef, useState } from "react";
import { useFrame } from "@react-three/fiber";
import { useGLTF } from "@react-three/drei";
import { SkeletonUtils } from "three-stdlib";
import * as THREE from "three";

import { ProceduralChibi } from "./ProceduralChibi";

const MODEL_BASE = "/3d/assets/models/characters";
const RIGGED = new Set(["zhongli", "hutao", "herta", "nicole", "aventurine", "pompom", "bangboo", "player"]);
const WAVE = "Armature|Wave_One_Hand|baselayer";
const STANDING = ["Stand_and_Chat", WAVE];

/**
 * L22: select clips by name so characters with Running as their first clip can stand still.
 */
const CLIP_PREFERENCE: Record<string, string[]> = {
  idle: STANDING,
  talk: STANDING,
  point: STANDING,
  walk: ["Walking"],
  run: ["Running"],
  sit: ["Sit_Cross_Legged", "Sitting_Answering_Questions"],
};
const IDLE_CLIP_SPEED = 0.35;

function characterClips(id: string, clips: THREE.AnimationClip[]): THREE.AnimationClip[] {
  if (id === "bangboo") {
    // The retargeted gesture also scales and translates leg bones. Keep its upper-body
    // rotations so the shopkeeper waves with the original proportions and feet on the floor.
    return clips.map((clip) => clip.name === WAVE
      ? new THREE.AnimationClip(clip.name, clip.duration, clip.tracks.filter((track) =>
        /(?:Spine\d*|Chest|Neck|Head|Shoulder|Arm|Hand)\.quaternion$/i.test(track.name)))
      : clip);
  }
  if (id === "pompom") {
    // The retargeted wrists pull the mesh through the floor. Keep the authored gait
    // and shoulder swings, leaving forearms and hands in their relaxed bind pose.
    return clips.map((clip) => new THREE.AnimationClip(clip.name, clip.duration,
      clip.tracks.filter((track) => !/(?:ForeArm|Hand)\.(?:quaternion|position)$/.test(track.name))));
  }
  return clips;
}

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
  const { cloned, scale, groundOffset } = useMemo(() => {
    const cloned = SkeletonUtils.clone(gltf.scene);
    // Several rigs have an Armature scale of 0.01. Measure in the original world
    // coordinates, then apply the visual transform outside the animation hierarchy.
    cloned.updateMatrixWorld(true);
    const box = new THREE.Box3().setFromObject(cloned);
    const rawHeight = box.max.y - box.min.y;
    const scale = rawHeight > 0 ? height / rawHeight : 1;
    cloned.traverse((child) => {
      if (child instanceof THREE.Mesh) child.castShadow = true;
      if (child instanceof THREE.SkinnedMesh && child.boundingBox) {
        // The limbs can extend beyond the rest pose. Leave room for gestures while
        // allowing Three to cull actors outside the camera and shadow frusta.
        child.boundingSphere = child.boundingBox.getBoundingSphere(new THREE.Sphere());
        child.boundingSphere.radius *= 2;
      }
    });
    return { cloned, scale, groundOffset: -box.min.y * scale };
  }, [gltf.scene, height]);
  const group = useRef<THREE.Group>(null);
  const mixer = useMemo(() => new THREE.AnimationMixer(cloned), [cloned]);
  const actions = useMemo(() => {
    const map: Record<string, THREE.AnimationAction> = {};
    for (const clip of characterClips(id, gltf.animations)) map[clip.name] = mixer.clipAction(clip, cloned);
    return map;
  }, [id, gltf.animations, mixer, cloned]);
  const current = useRef<THREE.AnimationAction | null>(null);
  const bob = useRef(0);

  useEffect(() => {
    const next = pickClip(actions, anim);
    if (!next) {
      current.current?.fadeOut(0.25);
      current.current = null;
      return;
    }
    next.timeScale = anim === "idle" && next.getClip().name === "Stand_and_Chat" ? IDLE_CLIP_SPEED : 1;
    if (current.current === next) return;
    next.reset().setEffectiveWeight(1).fadeIn(0.25).play();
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

  useEffect(() => () => {
    mixer.stopAllAction();
    current.current = null;
  }, [mixer]);

  return (
    <group ref={group}>
      <group scale={scale} position={[0, groundOffset, 0]}>
        <primitive object={cloned} />
      </group>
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
