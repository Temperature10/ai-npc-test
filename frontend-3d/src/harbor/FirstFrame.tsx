import { useGLTF } from "@react-three/drei";
import { useFrame } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import { seatContact } from "../scene/seatPose";
import * as T from "three";
import type { RainMirror } from "./coast/rain";

// Start both program variants together. Rendering immediately after each link
// would make ANGLE wait for dozens of programs one at a time on a cold visit.
export function FirstFrame({rain,onReady}:{rain:RainMirror;onReady:()=>void}){
  // A departing NPC can release the last copy of the standard clothing
  // shader while nearby actors use their portrait material. Keep the two
  // programs (sea reflection and screen) alive for this harbour session.
  // ANGLE can defer first use until a draw. Submit the borrowed skin in the
  // first frame only, with all writes disabled, for both render targets.
  const donor=useGLTF("/3d/assets/models/characters/player.glb").scene;
  const clothing=useMemo(()=>{
    const proxy=donor.clone();
    const support=seatContact(proxy,1,0);
    proxy.traverse(mesh=>{
      if(!(mesh instanceof T.SkinnedMesh))return;
      mesh.castShadow=mesh.frustumCulled=false;
      for(const material of [mesh.material].flat()){
        material.colorWrite=material.depthWrite=false;
      }
    });
    return {proxy,dispose:support.dispose};
  },[donor]);
  useEffect(()=>()=>{clothing.proxy.removeFromParent();clothing.dispose()},[clothing]);
  const pending=useRef(false);
  const frames=useRef(0);
  useFrame(({gl,scene,camera,clock})=>{
    if(rain.started){
      gl.render(scene,camera);
      if(frames.current===0)clothing.proxy.removeFromParent();
      if(++frames.current===2)onReady();
      return;
    }
    const start=()=>{
      rain.started=true;
      scene.userData.harborReady=true;
    };
    if(clock.elapsedTime>15){frames.current=0;start();return}
    if(pending.current||!scene.userData.skyReady||!rain.target||++frames.current<3)return;
    pending.current=true;
    frames.current=0;
    scene.add(clothing.proxy);
    const original=gl.getRenderTarget();
    try{
      // Reflect only layer zero. Compile a flat view without reparenting meshes
      // or touching the real transforms, light list or visibility.
      const shore=new T.Group();
      const materials=new Set<T.Material>();
      scene.traverse(o=>{
        if((o instanceof T.Mesh||o instanceof T.Points)&&o.layers.isEnabled(0)
           &&!Array.isArray(o.material)&&!materials.has(o.material)){
          materials.add(o.material);
          shore.children.push(o);
        }
      });
      gl.setRenderTarget(rain.target);
      gl.compile(shore,camera,scene);
      gl.setRenderTarget(original);
      void gl.compileAsync(scene,camera).then(start,start);
    }catch{
      // A driver without working parallel compilation can still draw directly.
      start();
    }finally{
      gl.setRenderTarget(original);
    }
  },1);
  return null;
}
