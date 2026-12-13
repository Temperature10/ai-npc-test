import * as T from "three";
import { useFrame } from "@react-three/fiber";
import { useEffect, useMemo } from "react";
import type { HarborMap } from "../types";
import { canvas, painted, random, SEA_LEVEL, SUN } from "./shared";
import type { RainMirror } from "./rain";
import { path } from "./paving";
import { berths } from "./Launches";

// Analytic derivatives of periodic wave trains, packed once. Scrolling different
// octaves in different directions gives short wind ripples above longer swells.
function waveSlopes() {
  const rand=random(3245), n=256, field=new Float32Array(n*n*2);
  const data=new Uint8Array(n*n*4), sin=new Float32Array(n);
  for(let i=0;i<n;i++)sin[i]=Math.sin(i*Math.PI*2/n);
  for(let k=0;k<48;k++) {
    const f=4+rand()**2*37,angle=(rand()-.5)*2.4+.26;
    const x=Math.round(f*Math.sin(angle)),z=Math.round(f*Math.cos(angle));
    const phase=Math.floor(rand()*n),gain=32/Math.sqrt(f);
    for(let i=0;i<n;i++)for(let j=0;j<n;j++){
      const v=gain*sin[(i*z+j*x+phase)&255],at=(i*n+j)*2;
      field[at]+=v*x/f;
      field[at+1]+=v*z/f;
    }
  }
  for(let i=0;i<n*n;i++){
    data[4*i]=T.MathUtils.clamp(128+field[i*2],0,255);
    data[4*i+1]=T.MathUtils.clamp(128+field[i*2+1],0,255);
    data[4*i+3]=255;
  }
  const t=new T.DataTexture(data,n,n);
  t.wrapS=t.wrapT=T.RepeatWrapping;
  t.generateMipmaps=true;
  t.minFilter=T.LinearMipmapLinearFilter;t.magFilter=T.LinearFilter;
  t.needsUpdate=true;
  return t;
}

function depthField(map:HarborMap) {
  const ctx=canvas(1024);
  ctx.scale(2,2);ctx.translate(256,256);
  ctx.fillStyle="black";ctx.fillRect(-256,-256,512,512);
  ctx.lineJoin="round";
  path(ctx,map.shore,false);
  for(let i=40;i>0;i--){
    const v=Math.round(255*Math.exp(-i/14));
    ctx.strokeStyle=`rgb(${v},0,0)`;ctx.lineWidth=i;ctx.stroke();
  }
  // Pack mooring occlusion in the blue channel. Preserve the red depth field.
  ctx.globalCompositeOperation="lighten";
  for(const [x,z,yaw,k] of berths){
    ctx.save();ctx.translate(x,z);ctx.rotate(-yaw);ctx.scale(3.8*k,1.92*k);
    const g=ctx.createRadialGradient(0,0,.14,0,0,1);
    g.addColorStop(0,"blue");g.addColorStop(1,"#000");
    ctx.fillStyle=g;ctx.fillRect(-1,-1,2,2);
    ctx.restore();
  }
  return painted(ctx,false);
}

const vertex=`
  uniform mat4 mirrorVP;
  varying vec4 reflected;
  varying vec3 world;
  void main(){
    vec4 p=modelMatrix*vec4(position,1.);
    world=p.xyz;
    reflected=mirrorVP*p;
    gl_Position=projectionMatrix*viewMatrix*p;
  }
`;
const fragment=`
  varying vec4 reflected;
  varying vec3 world;
  uniform float seconds;
  uniform vec3 sun;
  uniform sampler2D waves, mirror, shallows;
  vec2 slope(vec2 p){return texture2D(waves,p).rg*2.-1.;}
  void main(){
    vec2 p=world.xz;
    vec2 a=slope(p*.081+seconds*vec2(.013,-.017));
    vec2 b=slope(p.yx*.184+seconds*vec2(-.026,.009));
    vec2 c=slope(p*.48+seconds*vec2(.012,.05));
    vec3 depth=texture2D(shallows,p*vec2(1.,-1.)/512.+.5).rgb;
    float nearShore=depth.r;
    vec3 view=cameraPosition-world;
    float dist=length(view);view/=dist;
    float wake=sin(31.*length(a+b*.42)-seconds*4.2)*depth.b;
    float rebound=sin(62.*nearShore+1.3*b.y+seconds*2.6)*nearShore;
    vec2 tilt=.073*a+.06*b.yx+.039*c+vec2(.015*rebound,.013*wake);
    tilt*=.86+.19*cos(dot(p,vec2(.38,.24))-seconds*.82);
    vec3 n=normalize(vec3(tilt.x,1.,tilt.y));
    float facing=clamp(dot(n,view),0.,1.);
    float fresnel=.112+.79*pow(1.-facing,3.1);
    vec2 uv=reflected.xy/reflected.w*.5+.5;
    uv+=vec2(tilt.x*.164,tilt.y*.39)*(.95+nearShore*.21);
    vec2 edge=min(uv,1.-uv);
    float safe=smoothstep(.002,.064,min(edge.x,edge.y));
    vec3 reflectedLight=texture2D(mirror,clamp(uv,.002,.998)).rgb;
    float caustic=1.-smoothstep(.006,.087,abs(b.y+c.x*.47-a.y*.41));
    float glimmer=caustic*(.4+.6*smoothstep(-.16,.16,a.x-c.y));
    vec3 sea=mix(vec3(.008,.067,.11),vec3(.017,.29,.24),nearShore);
    float bed=smoothstep(.37,.88,nearShore)*smoothstep(.18,.78,facing);
    vec2 rubble=world.xz+tilt*.62;
    float mottled=slope(rubble*.13).x*.48+slope(rubble*.244).y*.35;
    sea+=vec3(.18,.22,.14)*bed*(.4+mottled);
    reflectedLight=mix(mix(vec3(.28,.44,.59),sea,facing),reflectedLight,safe);
    sea+=vec3(.046,.115,.078)*glimmer*nearShore;
    sea*=.78+.52*dot(n,sun)+.13*sin(a.x*7.+b.y*5.)*nearShore;
    sea*=1.-.48*smoothstep(.76,1.,nearShore);
    sea+=vec3(.03,.054,.048)*max(0.,rebound)*glimmer;
    vec3 color=mix(sea,reflectedLight*vec3(.81,.94,1.),fresnel);
    color*=1.-.76*depth.b;
    float glow=max(dot(reflect(-view,n),sun),0.);
    color+=vec3(1.,.86,.62)*(pow(glow,135.)*.43+pow(glow,1100.)*7.);
    color+=vec3(.45,.71,.69)*smoothstep(.96,1.04,nearShore+.08*b.x+.09*c.y);
    color=mix(color,vec3(.50,.69,.78),smoothstep(80.,410.,dist));
    gl_FragColor=vec4(color,1.);
    #include <tonemapping_fragment>
    #include <colorspace_fragment>
  }
`;

export function Water({map,low,rain}:{map:HarborMap;low:boolean;rain:RainMirror}) {
  const water=useMemo(()=>{
    const target=new T.WebGLRenderTarget(768,480,{type:T.HalfFloatType});
    const mirror=new T.PerspectiveCamera();
    const uniforms={
      waves:{value:waveSlopes()},shallows:{value:depthField(map)},mirror:{value:target.texture},
      mirrorVP:{value:new T.Matrix4()},seconds:{value:0},sun:{value:SUN}
    };
    const mat=new T.ShaderMaterial({uniforms,vertexShader:vertex,fragmentShader:fragment});
    const sea=new T.Mesh(new T.PlaneGeometry(1400,1400),mat);
    sea.rotation.x=-Math.PI/2;
    sea.position.y=SEA_LEVEL;
    sea.name="Marina · reflection";
    sea.renderOrder=3;
    return {target,mirror,uniforms,sea,dir:new T.Vector3(),last:-1,eye:new T.Vector3(),rot:new T.Quaternion()};
  },[map]);
  useEffect(()=>{
    rain.target=water.target;
    water.target.setSize(low?448:832,low?280:520);
    water.last=-1;
    return ()=>{rain.target=null};
  },[water,low,rain]);
  useEffect(()=>()=> {
    water.sea.geometry.dispose();water.sea.material.dispose();water.target.dispose();
    water.uniforms.waves.value.dispose();water.uniforms.shallows.value.dispose();
  },[water]);
  useFrame(({gl,scene,camera,clock})=>{
    if(!rain.started)return;
    const {sea,mirror,target,dir,uniforms,eye,rot}=water;
    const t=clock.elapsedTime;
    uniforms.seconds.value=t;
    // Reproject the last view between captures. A stationary camera still sees
    // the waves move, but the static town does not need to be drawn twice.
    const moved=eye.distanceToSquared(camera.position)>.006||rot.angleTo(camera.quaternion)>.009;
    if(water.last>=0 && t-water.last<(moved ? (low ? .095 : .044) : .45))return;
    eye.copy(camera.position);rot.copy(camera.quaternion);water.last=t;
    camera.getWorldDirection(dir);
    mirror.position.copy(eye);
    mirror.position.y=2*SEA_LEVEL-eye.y;
    dir.y=-dir.y;
    mirror.up.set(0,-1,0);
    mirror.lookAt(dir.add(mirror.position));
    mirror.projectionMatrix.copy(camera.projectionMatrix);
    mirror.projectionMatrix.elements[9]*=-1;
    mirror.projectionMatrixInverse.copy(mirror.projectionMatrix).invert();
    mirror.updateMatrixWorld();
    uniforms.mirrorVP.value.multiplyMatrices(mirror.projectionMatrix,mirror.matrixWorldInverse);
    const previous=gl.getRenderTarget();
    const shadowUpdate=gl.shadowMap.autoUpdate,dirty=gl.shadowMap.needsUpdate;
    // The main camera includes shutters, railings and shopfronts. Save the
    // first shadow pass for it rather than baking the simplified reflection.
    gl.shadowMap.needsUpdate=false;
    sea.visible=false;
    gl.shadowMap.autoUpdate=false;
    try {
      rain.lagoon.value=null;
      rain.reflecting.value=1;
      gl.setRenderTarget(target);
      gl.render(scene,mirror);
    } finally {
      gl.setRenderTarget(previous);
      rain.reflecting.value=0;
      rain.lagoon.value=target.texture;
      rain.lagoonVP.value.copy(uniforms.mirrorVP.value);
      gl.shadowMap.autoUpdate=shadowUpdate;
      gl.shadowMap.needsUpdate=dirty;
      sea.visible=true;
    }
  },-.5);
  return <primitive object={water.sea}/>;
}
