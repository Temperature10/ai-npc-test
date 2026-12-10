import { useEffect, useMemo, useState } from "react";
import { useGLTF } from "@react-three/drei";
import * as THREE from "three";

import type { MapLandmark } from "../types";

const MODEL_BASE = "/3d/assets/models/scene";

interface Calibration {
  scale_reference: Record<string, number>;
  landmarks: Record<string, {
    file: string;
    position: [number, number, number];
    scaleMode: string;
    targetSize: number;
    rotationYDeg: number;
    notes?: string;
  }>;
}

function LandmarkModel({ url, position, targetSize, rotationYDeg }: {
  url: string;
  position: [number, number, number];
  targetSize: number;
  rotationYDeg: number;
}) {
  const { scene } = useGLTF(url);
  const model = useMemo(() => {
    const clone = scene.clone(true);
    // Calibration gives a target width; normalise by the bounding box and sit it on y = 0 (L13).
    clone.updateMatrixWorld(true);
    const box = new THREE.Box3().setFromObject(clone);
    const size = new THREE.Vector3();
    box.getSize(size);
    const scale = size.x > 0 ? targetSize / size.x : 1;
    clone.scale.setScalar(scale);
    clone.updateMatrixWorld(true);
    const scaled = new THREE.Box3().setFromObject(clone);
    clone.position.y -= scaled.min.y;
    clone.traverse((child) => {
      const mesh = child as THREE.Mesh;
      if (mesh.isMesh) {
        mesh.castShadow = true;
        mesh.receiveShadow = true;
      }
    });
    return clone;
  }, [scene, targetSize]);

  return (
    <primitive
      object={model}
      position={position}
      rotation={[0, (rotationYDeg * Math.PI) / 180, 0]}
    />
  );
}

function EnvironmentModel() {
  const { scene } = useGLTF(`${MODEL_BASE}/starsea_island_environment.glb`);
  const model = useMemo(() => {
    const clone = scene.clone(true);
    clone.traverse((child) => {
      const mesh = child as THREE.Mesh;
      if (mesh.isMesh) mesh.receiveShadow = true;
    });
    return clone;
  }, [scene]);
  return <primitive object={model} />;
}

export function Island({ landmarks }: { landmarks: MapLandmark[] }) {
  const [calibration, setCalibration] = useState<Calibration | null>(null);

  useEffect(() => {
    fetch(`${MODEL_BASE}/landmark_calibration.json`)
      .then((response) => response.json())
      .then(setCalibration)
      .catch(() => setCalibration(null));
  }, []);

  return (
    <group>
      <EnvironmentModel />
      {calibration
        ? Object.entries(calibration.landmarks).map(([id, entry]) => (
            <LandmarkModel
              key={id}
              url={`${MODEL_BASE}/${entry.file}`}
              position={entry.position}
              targetSize={entry.targetSize}
              rotationYDeg={entry.rotationYDeg}
            />
          ))
        : landmarks.map((landmark) => (
            <mesh key={landmark.id} position={[landmark.x, 1.2, landmark.z]} castShadow>
              <boxGeometry args={[landmark.width * 1.6, 2.4, landmark.height * 1.6]} />
              <meshStandardMaterial color="#8aa6c8" />
            </mesh>
          ))}
    </group>
  );
}

useGLTF.preload(`${MODEL_BASE}/starsea_island_environment.glb`);
