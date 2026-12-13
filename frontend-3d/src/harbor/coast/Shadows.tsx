import { useEffect, useMemo } from "react";
import * as T from "three";
import { useFrame } from "@react-three/fiber";
import { canvas, painted, SUN } from "./shared";

export const ACTOR_LAYER=2;
export function Footfall({height}:{height:number}) {
  const shadow=useMemo(()=>{
    const ctx=canvas(96),g=ctx.createRadialGradient(48,48,0,48,48,48);
    g.addColorStop(0,"#170f0bc0");g.addColorStop(.4,"#22181276");g.addColorStop(1,"#22181200");
    ctx.fillStyle=g;ctx.fillRect(0,0,96,96);
    return painted(ctx);
  },[]);
  useEffect(()=>()=>shadow.dispose(),[shadow]);
  return <mesh rotation-x={-Math.PI/2} position-y={.026} renderOrder={5}>
    <planeGeometry args={[height*.86,height*.59]}/>
    <meshBasicMaterial map={shadow} transparent depthWrite={false}/>
  </mesh>;
}

// Capture only animated characters from the sun. Buildings and trees stay in
// the cached directional shadow map even as characters walk through the square.
export function ActorShadows({player,low}:{player:{pose:{x:number;z:number}};low:boolean}) {
  const pass=useMemo(()=>{
    const camera=new T.OrthographicCamera(-8,8,8,-8,.1,50);
    camera.layers.set(ACTOR_LAYER);
    const target=new T.WebGLRenderTarget(512,512);
    const ink=new T.MeshBasicMaterial({side:T.DoubleSide});
    const material=new T.ShaderMaterial({
      uniforms:{mask:{value:target.texture},vp:{value:new T.Matrix4()}},
      transparent:true,depthWrite:false,
      vertexShader:`uniform mat4 vp; varying vec2 loc;
        void main(){
          vec4 p=modelMatrix*vec4(position,1.);
          loc=(vp*p).xy*.5+.5;
          gl_Position=projectionMatrix*viewMatrix*p;
        }`,
      fragmentShader:`uniform sampler2D mask; varying vec2 loc;
        void main(){
          vec2 o=vec2(.0013,0.);
          float a=(texture2D(mask,loc+o.xy).a+texture2D(mask,loc-o.xy).a+
                   texture2D(mask,loc+o.yx).a+texture2D(mask,loc-o.yx).a)*.25;
          a*=1.-smoothstep(.37,.5,max(abs(loc.x-.5),abs(loc.y-.5)));
          gl_FragColor=vec4(.055,.065,.091,a*.53);
        }`
    });
    return {camera,target,material,ink,center:new T.Vector3(),clear:new T.Color(),last:-1};
  },[]);
  const plane=useMemo(()=>{
    const mesh=new T.Mesh(new T.PlaneGeometry(22,22),pass.material);
    mesh.rotation.x=-Math.PI/2;
    mesh.renderOrder=4;
    return mesh;
  },[pass]);
  useEffect(()=>()=>{pass.ink.dispose();pass.target.dispose();pass.material.dispose();plane.geometry.dispose()},[pass,plane]);
  useFrame(({gl,scene,clock})=>{
    if(!scene.userData.harborReady)return;
    if(clock.elapsedTime-pass.last<1/(low?15:30))return;
    pass.last=clock.elapsedTime;
    const {camera,center,material,ink,target,clear}=pass;
    const {x,z}=player.pose;
    center.set(x,0,z);
    plane.position.set(x,.022,z);
    camera.position.copy(center).addScaledVector(SUN,21);
    camera.lookAt(center);camera.updateMatrixWorld();
    material.uniforms.vp.value.multiplyMatrices(camera.projectionMatrix,camera.matrixWorldInverse);
    const bg=scene.background,override=scene.overrideMaterial,previous=gl.getRenderTarget();
    const alpha=gl.getClearAlpha();gl.getClearColor(clear);
    try{
      scene.background=null;scene.overrideMaterial=ink;
      gl.setClearColor(0,0);gl.setRenderTarget(target);gl.render(scene,camera);
    }finally{
      scene.background=bg;scene.overrideMaterial=override;
      gl.setClearColor(clear,alpha);gl.setRenderTarget(previous);
    }
  },-.25);
  return <primitive object={plane}/>;
}
