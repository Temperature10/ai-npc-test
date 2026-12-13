import { useEffect, useMemo, useRef } from "react";
import { useFrame } from "@react-three/fiber";
import * as T from "three";
import { SEA_LEVEL, canvas } from "../coast/shared";
import type { ActorTrack } from "../motion";

const COUNT=100;
export function Wake({rig,player,oars}:{rig:T.Group;player:ActorTrack;oars:{s:number;pivot:T.Group}[]}){
  const ref=useRef<T.InstancedMesh>(null);
  const pool=useMemo(()=>{
    const ctx=canvas(128);
    const g=ctx.createRadialGradient(64,64,0,64,64,64);
    g.addColorStop(0,"#fff0");g.addColorStop(.55,"#fff1");g.addColorStop(.76,"#fffb");g.addColorStop(.85,"#fff5");g.addColorStop(1,"#fff0");
    ctx.fillStyle=g;ctx.fillRect(0,0,128,128);
    const geometry=new T.PlaneGeometry(1,1);
    const fade=new T.InstancedBufferAttribute(new Float32Array(COUNT),1);
    geometry.setAttribute("strength",fade);
    const mat=new T.MeshBasicMaterial({map:new T.CanvasTexture(ctx.canvas),transparent:true,
      depthWrite:false,color:0xd2ffff,side:T.DoubleSide});
    mat.onBeforeCompile=shader=>{
      shader.vertexShader="attribute float strength; varying float falloff;\n"+
        shader.vertexShader.replace("#include <begin_vertex>","#include <begin_vertex>\nfalloff=strength;");
      shader.fragmentShader="varying float falloff;\n"+
        shader.fragmentShader.replace("#include <map_fragment>","#include <map_fragment>\ndiffuseColor.a*=falloff;");
    };
    const dots=Array.from({length:COUNT},()=>({x:0,z:0,born:-5,yaw:0,side:0,ripple:false}));
    return {geometry,mat,dots,fade,p:new T.Vector3(),tmp:new T.Object3D(),head:0,last:-1};
  },[]);
  useEffect(()=>()=>{pool.geometry.dispose();pool.mat.map?.dispose();pool.mat.dispose()},[pool]);
  useFrame(({clock})=>{
    const mesh=ref.current;
    if(!mesh)return;
    const {dots,fade,p,tmp}=pool;
    const now=clock.elapsedTime;
    const drop=(side:number,ripple:boolean)=>{
      const dot=dots[pool.head++%COUNT];
      dot.born=now;dot.x=p.x;dot.z=p.z;dot.side=side;
      dot.yaw=player.pose.yaw;dot.ripple=ripple;
    };
    if(now-pool.last>.066){
      pool.last=now;
      const speed=player.pose.speed??0;
      if(Math.abs(speed)>.28){
        for(const s of [-1,1]){
          rig.localToWorld(p.set(s*.49,0,-Math.sign(speed)*1.36));
          drop(s,false);
        }
      }
      for(const {s,pivot} of oars){
        if(!pivot.visible)continue;
        pivot.localToWorld(p.set(1.12*s,0,0));
        if(p.y<SEA_LEVEL+.036)drop(s,true);
      }
    }
    for(let i=0;i<COUNT;i++){
      const d=dots[i],t=now-d.born;
      if(t>1.65){fade.setX(i,0);continue}
      const drift=d.ripple?0:(.8+.127*Math.sin(27*i))*t*d.side;
      tmp.position.set(d.x+drift*Math.cos(d.yaw),SEA_LEVEL+.018,d.z-drift*Math.sin(d.yaw));
      tmp.rotation.set(-Math.PI/2,d.yaw-.29*d.side+.105*Math.cos(i*6.42),0,"YXZ");
      tmp.scale.set(.19+t*(d.ripple?.86:.54),d.ripple?.29+t*.93:1.19+t*.84,1);
      tmp.updateMatrix();mesh.setMatrixAt(i,tmp.matrix);
      fade.setX(i,(1-t/1.65)*(d.ripple?.77:.34+.075*Math.sin(i*4.27)));
    }
    fade.needsUpdate=mesh.instanceMatrix.needsUpdate=true;
  },-.9);
  return <instancedMesh ref={ref} args={[pool.geometry,pool.mat,COUNT]} frustumCulled={false} renderOrder={7}/>;
}
