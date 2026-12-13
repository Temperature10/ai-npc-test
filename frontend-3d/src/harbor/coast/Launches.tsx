import { useEffect, useMemo, useRef, useState } from "react";
import { distantGeometry } from "../../scene/actorLod";
import { useGLTF } from "@react-three/drei";
import { useFrame } from "@react-three/fiber";
import * as T from "three";
import { ASSETS, SEA_LEVEL } from "./shared";

// Static moorings outside the pedestrian grid, X, Z, heading and hull scale.
export const berths=[
  [32.88,57.5,.18,1], [46.6,59.9,.1,.96], [19.2,3.86,-.24,.94],
  [-3.6,12.6,.96,.86], [48,8.6,-.3,.94], [58.3,12.1,.05,1.03],
  [22,36.5,-.81,.93], [106,8,-.58,1.15], [84,6,.21,.92],
];

// Shared by the rendered hull and the shore end of the bow line.
export function berthPose(pose:T.Object3D,i:number,t:number){
  const [x,z,a,k]=berths[i];
  const phase=t*1.62/Math.sqrt(k)+2.8*i;
  pose.position.set(x,SEA_LEVEL+Math.sin(phase)*.037,z);
  pose.rotation.set(.025*Math.sin(phase*.78),a+Math.cos(phase*.23)*.026,.014*Math.cos(phase),"YXZ");
  pose.scale.setScalar(k);
  pose.updateMatrix();
  return pose.matrix;
}

export function Launches({detail=1}:{detail?:number}){
  const {scene}=useGLTF(ASSETS+"gozzo.glb");
  const model=scene.children[0] as T.Mesh;
  const ref=useRef<T.InstancedMesh>(null),far=useRef<T.InstancedMesh>(null);
  const [reduced,setReduced]=useState<T.BufferGeometry|null>(null);
  useEffect(()=>{
    let mounted=true;
    void distantGeometry(model.geometry).then(result=>{if(mounted)setReduced(result)});
    return ()=>{mounted=false};
  },[model.geometry]);
  const pose=useMemo(()=>new T.Object3D(),[]);
  const view=useMemo(()=>({
    vp:new T.Matrix4(),frustum:new T.Frustum(),bounds:new T.Sphere(),far:berths.map(()=>false)
  }),[]);
  useFrame(({clock,camera})=>{
    const boats=ref.current;
    if(!boats)return;
    if(!model.geometry.boundingSphere)model.geometry.computeBoundingSphere();
    camera.updateMatrixWorld();
    view.frustum.setFromProjectionMatrix(view.vp.multiplyMatrices(camera.projectionMatrix,camera.matrixWorldInverse));
    let nearCount=0,farCount=0;
    const t=clock.elapsedTime;
    berths.forEach((_,i)=>{
      berthPose(pose,i,t);
      // Cull a hull only if both it and its reflection are outside the view.
      const sphere=view.bounds.copy(model.geometry.boundingSphere!).applyMatrix4(pose.matrix);
      sphere.radius+=.45;
      if(!view.frustum.intersectsSphere(sphere)){
        sphere.center.y=2*SEA_LEVEL-sphere.center.y;
        if(!view.frustum.intersectsSphere(sphere))return;
      }
      view.far[i]=camera.position.distanceToSquared(pose.position)>(detail*30+(view.far[i]?-2:2))**2;
      if(view.far[i] && far.current)far.current.setMatrixAt(farCount++,pose.matrix);
      else boats.setMatrixAt(nearCount++,pose.matrix);
    });
    boats.count=nearCount;
    boats.visible=nearCount>0;
    if(nearCount){boats.instanceMatrix.needsUpdate=true;boats.computeBoundingSphere()}
    if(far.current){
      far.current.count=farCount;
      far.current.visible=farCount>0;
      if(farCount){far.current.instanceMatrix.needsUpdate=true;far.current.computeBoundingSphere()}
    }
  },-.68);
  return <>
    <instancedMesh ref={ref} args={[model.geometry,model.material,berths.length]} receiveShadow/>
    {reduced&&<instancedMesh ref={far} args={[reduced,model.material,berths.length]} receiveShadow/>}
  </>;
}
