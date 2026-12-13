import * as T from "three";
import type { HarborMap, Pair } from "../types";
import { wetLimestone, type RainMirror } from "./rain";
import { piazzaSites } from "./sites";
import { Batch, canvas, painted, random, surface } from "./shared";

export function path(ctx:CanvasRenderingContext2D, points:Pair[], closed=true) {
  ctx.beginPath();
  for (const [x,z] of points) ctx.lineTo(x,z);
  if(closed)ctx.closePath();
}

// R selects paving, G carries baked occlusion. The mask uses the map's XZ axes,
// independent of the physical tiling scale of either surface.
export function paving(parent:T.Group, map:HarborMap,mirror:RainMirror) {
  const ctx=canvas(2048);
  ctx.scale(4,4);
  ctx.translate(256,256);
  ctx.lineJoin=ctx.lineCap="round";
  ctx.fillStyle="#00ff00";
  ctx.fillRect(-256,-256,512,512);
  ctx.fillStyle=ctx.strokeStyle="#ffff00";
  for(const b of map.buildings) {
    path(ctx,b.footprint);
    ctx.lineWidth=6;
    ctx.stroke();ctx.fill();
  }
  path(ctx,map.shore,false);
  ctx.lineWidth=10;
  ctx.stroke();
  path(ctx,map.plaza);
  ctx.fill();
  for(const road of map.roads) {
    path(ctx,road.points,road.area);
    ctx.lineWidth=road.width+.42;
    ctx.stroke();
    if(road.area)ctx.fill();
  }
  const {pool,at}=piazzaSites(map);
  ctx.beginPath();ctx.arc(pool.x,pool.z,3.88,0,Math.PI*2);ctx.fill();
  path(ctx,[at(-3.93,-2),at(3.93,-2),at(3.93,3.88),at(-3.93,3.88)]);ctx.fill();
  const active=ctx.getImageData(0,0,2048,2048).data;
  const green=(x:number,z:number)=>active[4*(Math.floor(z*4+1024)*2048+Math.floor(x*4+1024))]<60;
  for(const b of map.buildings) {
    path(ctx,b.footprint);
    for(const [w,a] of [[3,.085],[1.35,.12],[.65,.22],[.32,.36]]) {
      ctx.strokeStyle=`rgba(255,0,0,${a})`;
      ctx.lineWidth=w;
      ctx.stroke();
    }
  }
  for(const [w,alpha] of [[.88,.19],[.47,.32],[.18,.52]]){
    ctx.strokeStyle=`rgba(255,0,0,${alpha})`;ctx.lineWidth=w;
    ctx.beginPath();ctx.arc(pool.x,pool.z,2.85,0,Math.PI*2);ctx.stroke();
    path(ctx,[at(-3.63,-1.86),at(3.63,-1.86),at(3.63,2.43),at(-3.63,2.43)]);ctx.stroke();
  }
  // Broad, indirect occlusion from the buildings and under the pavilion.
  // Preserve the path mask in R, multiply only sky visibility in G.
  ctx.globalCompositeOperation="multiply";
  for(const b of map.buildings){
    path(ctx,b.footprint);
    for(const [w,a] of [[9,.042],[5,.062],[2.4,.095],[1.1,.16]]){
      ctx.strokeStyle=`rgba(255,0,255,${a})`;ctx.lineWidth=w;ctx.stroke();
    }
  }
  function shade(x:number,z:number,w:number,h:number,opacity:number){
    ctx.save();ctx.translate(x,z);ctx.scale(w,h);
    const grad=ctx.createRadialGradient(0,0,.05,0,0,1);
    grad.addColorStop(0,`rgba(255,0,255,${opacity})`);
    grad.addColorStop(.46,`rgba(255,0,255,${opacity*.55})`);
    grad.addColorStop(1,"rgba(255,0,255,0)");
    ctx.fillStyle=grad;ctx.fillRect(-1,-1,2,2);ctx.restore();
  }
  shade(pool.x,pool.z,4.83,4.83,.58);
  for(const u of [-2.86,-1.52,0,1.52,2.86]){
    const [x,z]=at(u,.3);
    shade(x,z,3.7,3.7,.37);
  }
  for(const {x,z} of [map.landmarks.shop,map.landmarks.workshop]){
    shade(x,z,3.1,2.6,.15);
  }
  const cart=map.landmarks.shop,observatory=map.landmarks.workshop;
  shade(cart.x-5,cart.z+4,1.62,1.31,.79);
  shade(observatory.x-1.5,observatory.z+1.3,.78,.78,.53);
  for(const s of [-1,1])
    shade(cart.x-5+1.063*s*Math.cos(2.37),cart.z+4-1.063*s*Math.sin(2.37),.32,.34,.89);
  for(let i=0;i<3;i++){
    const a=i*2*Math.PI/3-.7;
    shade(observatory.x-1.5+.427*Math.cos(a),observatory.z+1.3+.427*Math.sin(a),.21,.21,.83);
  }
  const mask=painted(ctx,false);
  const pasture=surface("aerial_grass_rock");
  const paving=surface("cobblestone_floor_08");
  const normal=surface("cobblestone_floor_08",true);
  const land:Pair[]=[...map.shore,[144,-315],[-355,-315],[-355,310],[300,310],[300,166]];
  const geo=new T.ShapeGeometry(new T.Shape(land.map(([x,z])=>new T.Vector2(x,-z))));
  // ShapeGeometry generates non-normalised XY UVs, so the scan spans 2.68 metres.
  const stone=new T.MeshStandardMaterial({map:paving,normalMap:normal,roughness:.86,normalScale:new T.Vector2(.68,.68)});
  paving.repeat.setScalar(1/2.68);
  normal.repeat.copy(paving.repeat);
  stone.onBeforeCompile=s=>{
    s.uniforms.zones={value:mask};
    s.uniforms.pasture={value:pasture};
    s.fragmentShader="uniform sampler2D zones, pasture;\n"+s.fragmentShader.replace("#include <map_fragment>",`
      vec2 zone=texture2D(zones,vMapUv*(2.68/512.)+.5).rg;
      vec3 rock=texture2D(map,vMapUv).rgb;
      vec3 grass=texture2D(pasture,vMapUv*.34).rgb;
      float paved=smoothstep(.33,.67,zone.r+grass.r*.3-.05);
      float patina=.66+.62*texture2D(pasture,vMapUv*.13).g;
      float warm=texture2D(map,vMapUv*.34+vec2(.15,.372)).r;
      rock*=vec3(.89,.89,.91)*(.79+warm*.52);
      grass*=vec3(.83,.78,.89);
      diffuseColor.rgb *= zone.g*mix(grass*vec3(.56,.98,.69),
        rock*vec3(1.09,1.03,.96),paved)*patina;
    `).replace("#include <normal_fragment_maps>",`
      vec3 nm=texture2D(normalMap,vNormalMapUv).xyz*2.-1.;
      nm.xy *= normalScale * mix(.12,1.,paved);
      normal=normalize(tbn*nm);
    `);
    wetLimestone(s,mirror);
  };
  stone.addEventListener("dispose",()=>{mask.dispose();pasture.dispose()});
  const ground=new T.Mesh(geo,stone);
  ground.name="Piazzetta · limestone setts";
  ground.rotation.x=-Math.PI/2;
  ground.position.y=-.025;
  ground.receiveShadow=true;
  parent.add(ground);

  // Separate coping stones above a dark tidal band. Do not bridge bends in the quay.
  const rand=random(191);
  const curb=new Batch(new T.BoxGeometry(),new T.MeshStandardMaterial({
    map:surface("rough_plaster_03"),roughness:.93
  }));
  for(let i=1;i<map.shore.length;i++) {
    const [x,z]=map.shore[i-1], [u,v]=map.shore[i];
    const dx=u-x,dz=v-z,len=Math.hypot(dx,dz);
    const count=Math.max(1,Math.round(len/1.28)),yaw=-Math.atan2(dz,dx);
    for(let j=0;j<count;j++){
      const t=(j+.5)/count,px=x+t*dx,pz=z+t*dz;
      const tint=1.27+.58*rand();
      curb.add(px,-.32,pz,len/count+.012,.68,.42,0x66746b,yaw);
      curb.add(px,.042,pz,len/count-.014,.18+rand()*.018,.55,new T.Color(1,.98,.91).multiplyScalar(tint),yaw);
    }
  }
  curb.finish(parent,"Salted limestone · quay");
  // Add planter, bench, post and tree occlusion once, after placement.
  const bake=()=>{
    const m=new T.Matrix4(),p=new T.Vector3(),q=new T.Quaternion(),size=new T.Vector3();
    for(const name of ["Trunks · olive and pine","promenade · post","promenade · block","promenade · pot"]){
      const parts=parent.getObjectByName(name) as T.InstancedMesh;
      if(!parts)continue;
      for(let i=0;i<parts.count;i++){
        parts.getMatrixAt(i,m);m.decompose(p,q,size);
        if(size.x<.045||size.x>3.1||p.y<0||p.y-size.y*.5>.08)continue;
        const r=Math.max(.39,Math.max(size.x,size.z)*1.6);
        if(name.startsWith("Trunks")&&size.x>.27)shade(p.x,p.z,4.7,4.7,.57);
        shade(p.x,p.z,r,r,.73);shade(p.x,p.z,r*2.46,r*2.46,.25);
      }
    }
    mask.needsUpdate=true;
  };
  const shadeTree=(x:number,z:number,width:number)=>{
    shade(x,z,width*.67,width*.68,.48);
    shade(x,z,.95,1.02,.46);
    shade(x,z,.39,.42,.84);
  };
  return {green,bake,shadeTree};
}
