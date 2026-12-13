import { useEffect, useMemo, useRef, useState } from "react";
import { useFrame } from "@react-three/fiber";
import { useGLTF } from "@react-three/drei";
import { SkeletonUtils } from "three-stdlib";
import * as THREE from "three";

import { ProceduralChibi } from "./ProceduralChibi";
import { avatarAsset, stelleFloor } from "./avatar";
import { actorDetail } from "./actorLod";
import { centeredStand, idleOffset, relaxedStand } from "./harborPose";
import { closePortrait } from "./portrait";
import { seatContact, seatedClips } from "./seatPose";

const MODEL_BASE = "/3d/assets/models/characters";
const RIGGED = new Set(["zhongli", "hutao", "herta", "nicole", "aventurine", "pompom", "bangboo", "player"]);
const WAVE = "Armature|Wave_One_Hand|baselayer";
const STANDING = ["Stand_and_Chat", WAVE, "harbor_rest"];

/**
 * L22: select clips by name so characters with Running as their first clip can stand still.
 */
const CLIP_PREFERENCE: Record<string, string[]> = {
  idle: STANDING,
  talk: STANDING,
  point: STANDING,
  walk: ["Walking"],
  run: ["Running"],
  sit: ["harbor_bench", "Sit_Cross_Legged", "Sitting_Answering_Questions"],
  chair: ["harbor_chair", "Sitting_Answering_Questions", "Sit_Cross_Legged"],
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

function RiggedCharacter({ id, anim, height, color, centerMotion, shadowLayer, lodDistance, portraitRange=0 }: {
  portraitRange?: number;
  lodDistance?: number;
  shadowLayer?: number;
  centerMotion: boolean;
  id: string;
  anim: string;
  height: number;
  color: string;
}) {
  const { skin, url } = avatarAsset(id, centerMotion);
  const gltf = useGLTF(url);
  const donor = useGLTF(`${MODEL_BASE}/player.glb`);
  const { cloned, scale, groundOffset, seats, support } = useMemo(() => {
    const cloned = SkeletonUtils.clone(gltf.scene);
    // Several rigs have an Armature scale of 0.01. Measure in the original world
    // coordinates, then apply the visual transform outside the animation hierarchy.
    cloned.updateMatrixWorld(true);
    const box = new THREE.Box3().setFromObject(cloned);
    const rawHeight = box.max.y - box.min.y;
    const scale = rawHeight > 0 ? height / rawHeight : 1;
    cloned.traverse((child) => {
      if (child instanceof THREE.Mesh) {
        child.castShadow = shadowLayer === undefined;
        if (shadowLayer !== undefined) {
          child.layers.enable(shadowLayer);
          child.receiveShadow = true;
        }
      }
      if (child instanceof THREE.SkinnedMesh && child.boundingBox) {
        // The limbs can extend beyond the rest pose. Leave room for gestures while
        // allowing Three to cull actors outside the camera and shadow frusta.
        child.boundingSphere = child.boundingBox.getBoundingSphere(new THREE.Sphere());
        child.boundingSphere.radius *= 2;
      }
    });
    const groundOffset = -box.min.y * scale;
    // Stelle's own seated clip is a floor pose. Borrow only the old chair rotations,
    // including for the driver's IK. Her limbs, walk, run and idle stay native.
    const seats = centerMotion && id!=="bangboo" ? seatedClips(cloned, skin==="stelle" ? [] : gltf.animations,
      donor.animations, scale, groundOffset, height) : [];
    const support = seats.length ? seatContact(cloned, scale, groundOffset) : undefined;
    return { cloned, scale, groundOffset, seats, support };
  }, [gltf.scene, gltf.animations, donor.animations, height, shadowLayer, id, centerMotion, skin]);
  const group = useRef<THREE.Group>(null);
  const mixer = useMemo(() => new THREE.AnimationMixer(cloned), [cloned]);
  const actions = useMemo(() => {
    const map: Record<string, THREE.AnimationAction> = {};
    for (const clip of characterClips(id, [...gltf.animations,...seats])) {
      map[clip.name] = mixer.clipAction(centerMotion ? centeredStand(clip) : clip, cloned);
    }
    if(centerMotion && !STANDING.some(name=>map[name])){
      map.harbor_rest=mixer.clipAction(relaxedStand(cloned,id==="pompom"),cloned);
    }
    return map;
  }, [id, gltf.animations, mixer, cloned, centerMotion, seats]);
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
    if (centerMotion && anim === "idle") next.time = idleOffset(id, next.getClip());
    current.current?.fadeOut(0.25);
    current.current = next;
  }, [actions, anim, centerMotion, id]);

  const lod = useRef<ReturnType<typeof actorDetail> | null>(null);
  const close = useRef<ReturnType<typeof closePortrait>>();
  useEffect(()=>{
    if(!centerMotion)return;
    const detail=closePortrait(cloned,skin);
    close.current=detail;
    return ()=>{detail?.dispose();close.current=undefined};
  },[cloned,centerMotion,skin]);
  const position = useMemo(() => new THREE.Vector3(), []);
  const accrued = useRef(0);
  const enableLod = lodDistance !== undefined;
  useEffect(() => {
    if (!enableLod) return;
    const detail = actorDetail(cloned);
    lod.current = detail;
    return () => { detail.dispose(); lod.current = null; };
  }, [cloned, enableLod]);
  useFrame(({ camera }, dt) => {
    if (!group.current) return;
    accrued.current += dt;
    if (lod.current || close.current) {
      group.current.getWorldPosition(position);
      const distance=camera.position.distanceToSquared(position);
      const far = lodDistance!==undefined && lod.current?.update(distance,lodDistance);
      close.current?.update(distance,portraitRange,dt,anim==="run"?1:anim==="walk"?.44:0);
      // Only throttle the distant skeleton. Travel and camera interpolation still run every frame.
      if (far && accrued.current < 1 / 24) return;
    }
    const delta = accrued.current;
    accrued.current = 0;
    mixer.update(delta);
    support?.update(actions.harbor_bench, actions.harbor_chair);
    if (skin === "stelle") {
      group.current.position.y = stelleFloor(actions, height);
    } else if (anim === "idle" || anim === "talk" || anim === "point") {
      bob.current += delta;
      group.current.position.y = Math.sin(bob.current * 1.6) * 0.012;
    } else {
      group.current.position.y = 0;
    }
  });

  useEffect(() => () => support?.dispose(), [support]);
  useEffect(() => () => {
    mixer.stopAllAction();
    current.current = null;
  }, [mixer]);

  return (
    <group ref={group}>
      <group scale={scale} position={[0, groundOffset, 0]}>
        <primitive object={cloned} />
      </group>
      {shadowLayer === undefined && <mesh position={[0, 0.02, 0]} rotation={[-Math.PI / 2, 0, 0]}>
        <circleGeometry args={[height * 0.32, 24]} />
        <meshBasicMaterial color={color} transparent opacity={0.22} />
      </mesh>}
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

export function Character({ id, anim, color, height, centerMotion = false, shadowLayer, lodDistance, portraitRange }: {
  portraitRange?: number;
  lodDistance?: number;
  shadowLayer?: number;
  centerMotion?: boolean;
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
  return <RiggedCharacter id={id} anim={anim} color={color} height={height} centerMotion={centerMotion}
    shadowLayer={shadowLayer} lodDistance={lodDistance} portraitRange={portraitRange} />;
}

for (const id of RIGGED) useGLTF.preload(`${MODEL_BASE}/${id}.glb`);
