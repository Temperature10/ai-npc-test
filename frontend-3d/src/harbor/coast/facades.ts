import * as T from "three";
import { addArchitecture } from "./architecture.js";
import type { HarborMap } from "../types";
import { Batch, canvas, painted, random, surface } from "./shared";
import { seaBreeze } from "./linen";
import { displays } from "./displays";
import { openWindows, gatheredLinen, shutterLeaf } from "./reveals";
import { installFronts } from "./fronts";
import { shutterOpening } from "./frontage";
import { climbers } from "./pergola";
import { shopfronts } from "./shopfronts";

import { glass } from "./glass";
import { cutStone, masonry } from "./masonry";

function louvres() {
  const ctx=canvas(128,384);
  ctx.fillStyle="#adaead";ctx.fillRect(0,0,128,384);
  for(let side=0;side<2;side++){
    const y=12+side*187;
    ctx.fillStyle="#343539";ctx.fillRect(9,y-4,110,179);
    for(let j=0;j<14;j++){
      const v=y+j*12;
      const g=ctx.createLinearGradient(0,v,0,v+11);
      g.addColorStop(0,"#454847");g.addColorStop(.85,"#e8e8da");g.addColorStop(.92,"#fcfced");
      ctx.fillStyle=g;ctx.fillRect(11,v,106,11);
    }
  }
  const rand=random(668);
  for(let i=0;i<4100;i++){
    ctx.fillStyle=rand()>.5?"#17272329":"#ffffee1a";
    ctx.fillRect(rand()*128,rand()*384,1,rand()*9);
  }
  for(const y of [15,182,353]){
    ctx.fillStyle="#383838";ctx.fillRect(0,y,14,8);
    ctx.fillStyle="#e2ddd0";ctx.fillRect(2,y+2,3,3);
  }
  return painted(ctx);
}

function plaster(mesh:T.Mesh<T.BufferGeometry,T.MeshStandardMaterial>,map:HarborMap,time:T.IUniform<number>){
  const g=mesh.geometry,mat=mesh.material;
  const p=g.attributes.position,n=g.attributes.normal,uv:number[]=[];
  // Evaluate water visibility on the CPU once, along the actual quay. Inland
  // walls and back faces never receive the glancing colour of the water.
  const bounce=new Float32Array(p.count);
  const shore=map.shore.slice(1).map(([u,v],i)=>{
    const [x,z]=map.shore[i],dx=u-x,dz=v-z;
    return {x,z,dx,dz,len2:dx*dx+dz*dz};
  });
  for(let i=0;i<p.count;i++){
    const x=p.getX(i),z=p.getZ(i);
    for(const a of shore){
      const t=T.MathUtils.clamp(((x-a.x)*a.dx+(z-a.z)*a.dz)/(a.len2||1),0,1);
      const dx=a.x+t*a.dx-x,dz=a.z+t*a.dz-z;
      if(dx*dx+dz*dz>24*24)continue;
      const d=Math.hypot(dx,dz);
      const facing=(n.getX(i)*dx+n.getZ(i)*dz)/Math.max(.1,d);
      bounce[i]=Math.max(bounce[i],facing*(1-d/24));
    }
    const u=n.getZ(i)*p.getX(i)-n.getX(i)*p.getZ(i);
    uv.push(u/3.74,p.getY(i)/3.74);
  }
  g.setAttribute("reflected",new T.BufferAttribute(bounce,1));
  g.setAttribute("uv",new T.Float32BufferAttribute(uv,2));
  mat.map=surface("yellow_plaster");
  mat.normalMap=surface("yellow_plaster",true);
  mat.normalScale.setScalar(1.04);
  const base=surface("rough_plaster_03"),cracks=surface("worn_cracked_plaster");
  mat.onBeforeCompile=s=>{
    s.uniforms.eroded={value:base};s.uniforms.craquelure={value:cracks};
    s.uniforms.tideTime=time;
    s.vertexShader="attribute float eaves,reflected; varying vec2 exposure;\n"+s.vertexShader.replace("#include <begin_vertex>",`
      #include <begin_vertex>
      exposure=vec2(eaves,reflected);
    `);
    s.fragmentShader="varying vec2 exposure; uniform float tideTime; uniform sampler2D eroded,craquelure;\n"+s.fragmentShader.replace("#include <map_fragment>",`
      vec2 m=vMapUv*3.74;
      float height=m.y;
      float lime=dot(texture2D(map,vMapUv).rgb,vec3(.32,.56,.12));
      vec3 aggregate=texture2D(eroded,m*.295+vec2(.034,.32)).rgb;
      float runoff=texture2D(eroded,m*vec2(.49,.052)).r;
      float wear=texture2D(eroded,m*.127).g;
      float crack=texture2D(craquelure,m*.425+vec2(.138,.213)).g;
      float tide=1.-smoothstep(.65,2.87,height+runoff*.65);
      float lichen=1.-smoothstep(.074,.29,wear*.59+.32*aggregate.r+.35*lime-tide*.11);
      float shell=1.-smoothstep(.12,.15,.39*lime+.29*aggregate.r+.53*wear-tide*.129);
      vec3 pigment=diffuseColor.rgb*clamp(.39+1.68*lime+.63*wear,.48,1.36);
      pigment*=mix(.92+.38*crack,.65+1.66*crack,lichen*.67+tide*.27);
      pigment*=1.-tide*.26-.092*lichen;
      pigment=mix(pigment,aggregate*vec3(1.1,1.,.88),.078+.17*lichen+.54*shell);
      float shelter=1.-smoothstep(.025,1.02,exposure.x);
      float foot=1.-smoothstep(.0,.83,height);
      diffuseColor.rgb=pigment*(.88+.28*runoff)*(1.-shelter*.33-foot*.34);
    `).replace("#include <opaque_fragment>",`
      // Soft bounced light from sunlit paving, plus moving blue-green
      // caustics confined to the first few metres of waterfront plaster.
      float low=1.-smoothstep(0.,5.4,height);
      outgoingLight+=diffuseColor.rgb*vec3(.133,.086,.042)*low;
      if(exposure.y>.001 && height<5.4){
        vec2 p=m*vec2(2.78,6.3);
        float wave=sin(p.x+.78*tideTime+sin(p.y*.4))+cos(p.y+.39*tideTime+sin(.72*p.x-.65*tideTime));
        outgoingLight+=vec3(.068,.134,.143)*low*exposure.y*(.31+.72*exp(-4.5*abs(wave)));
      }
      #include <opaque_fragment>
    `);
  };
  mat.addEventListener("dispose",()=>{base.dispose();cracks.dispose()});
}

function flowers(){
  const ctx=canvas(256,128), rand=random(336);
  for(let i=0;i<490;i++){
    const x=18+220*rand(), y=35+74*rand()+Math.abs(x-128)*.1;
    ctx.fillStyle=["#1d3414","#586528","#7c8934","#35502a"][i%4];
    ctx.beginPath();ctx.ellipse(x,y,5+rand()*10,3+rand()*5,rand()*6,0,6.29);ctx.fill();
  }
  for(let i=0;i<20;i++){
    const x=16+224*rand(),y=23+67*rand();
    for(let j=0;j<12;j++){
      ctx.fillStyle=["#a8182e","#d12b43","#84202c","#f87371","#fa5562"][j%5];
      ctx.beginPath();ctx.arc(x+rand()*22-11,y+rand()*21-10,3+rand()*4,0,6.3);ctx.fill();
    }
  }
  return painted(ctx);
}

export function facades(parent:T.Group,map:HarborMap,time:T.IUniform<number>,custom:T.Object3D) {
  // Preserve the original footprints, party-wall test and roof ridges. Only
  // the palette and the meshes created for this play session are customised.
  const rand=random(773);
  const palette=["#df986d","#e7ba80","#e1c79e","#d57961","#f2d4aa","#c66b55","#dda354","#c5b6a4"];
  const group=addArchitecture(parent,map.buildings.map(b=>({...b,color:palette[Math.floor(rand()*palette.length)]}))) as T.Group;
  const hidden=installFronts(parent,group,map,custom);
  const wall=group.getObjectByName("wall") as T.Mesh<T.BufferGeometry,T.MeshStandardMaterial>;
  const recesses=openWindows(wall.geometry,group.getObjectByName("pane") as T.InstancedMesh,hidden);
  plaster(wall,map,time);
  const roof=group.getObjectByName("roof") as T.Mesh<T.BufferGeometry,T.MeshStandardMaterial>;
  roof.material.map?.dispose();
  roof.material.map=surface("clay_roof_tiles_02");
  roof.material.normalMap=surface("clay_roof_tiles_02",true);
  roof.material.map.repeat.set(.27,-.29);
  roof.material.normalMap.repeat.copy(roof.material.map.repeat);
  roof.material.normalScale.setScalar(.85);
  roof.material.vertexColors=false;
  const pane=group.getObjectByName("pane") as T.InstancedMesh<T.PlaneGeometry,T.MeshStandardMaterial>;
  const shop=new Float32Array(pane.count);
  const counters=displays(parent);
  glass(pane);
  const shutter=group.getObjectByName("shutter") as typeof pane;
  const trimDepth=map.collision?.trim??.25;
  const shops=shopfronts(parent,pane,shutter,time,recesses,trimDepth,hidden);
  shutter.material.map?.dispose();shutter.material.map=louvres();
  shutter.material.side=T.DoubleSide;
  // Use the louvre profile to catch raking light on the projecting slats.
  shutter.material.bumpMap=shutter.material.map;
  shutter.material.bumpScale=.021;
  const trim=group.getObjectByName("trim") as T.InstancedMesh<T.BoxGeometry,T.MeshStandardMaterial>;
  const details=masonry(parent,trim),vines=climbers(time);
  trim.material.dispose();trim.material=cutStone();
  const matrix=new T.Matrix4(),col=new T.Color(),pos=new T.Vector3(),scale=new T.Vector3(),quat=new T.Quaternion();
  const casing=new Batch(new T.BoxGeometry(),cutStone());
  const blades=new Batch(shutterLeaf(),new T.MeshStandardMaterial({roughness:.69}));
  const cloth=new T.MeshStandardMaterial({roughness:.96,side:T.DoubleSide});
  cloth.onBeforeCompile=s=>{
    s.uniforms.gust=time;
    s.vertexShader="uniform float gust;\n"+seaBreeze+s.vertexShader.replace("#include <begin_vertex>",`
      #include <begin_vertex>
      float flow=portWind(gust-.62,instanceMatrix[3].xz);
      transformed.z+=(.5-position.y)*.016*flow;
      transformed.x+=.033*(.5-position.y)*flow;
    `);
  };
  const linen=new Batch(gatheredLinen(),cloth);
  const hinge=new Batch(new T.BoxGeometry(),new T.MeshStandardMaterial({roughness:.54,metalness:.51}));
  const blooms=new Batch(new T.PlaneGeometry(),new T.MeshLambertMaterial({
    map:flowers(),alphaTest:.36,side:T.DoubleSide
  }));
  const paint=[0x1e5348,0x524032,0x205058,0x35675d,0x3e5043,0x365058,0x23504b,0x56633f];
  const dark=new T.Color("#292f2d");
  const sprays=random(291);
  function planter(x:number,y:number,z:number,w:number,yaw:number){
    const color=[0xfffaf0,0xf2d5ff,0xffeedd,0xffbd77,0xd99bff][Math.floor(sprays()*5)];
    blooms.add(x,y,z,w,.49+.157*sprays(),1,color,yaw,0,(sprays()-.5)*.131);
    for(const side of [-1,1])blooms.add(x+side*w*.337*Math.cos(yaw),y-.057,z-side*w*.337*Math.sin(yaw),
      w*.42,.378,1,color,yaw+side*.99,.14,side*.37);
  }
  for(let i=0;i<shutter.count;i++){
    shutter.getMatrixAt(i,matrix);matrix.decompose(pos,quat,scale);
    const yaw=Math.atan2(matrix.elements[8],matrix.elements[10]);
    const plane=Math.round((pos.x*Math.sin(yaw)+pos.z*Math.cos(yaw))*4);
    const finish=paint[Math.floor(Math.abs(Math.sin(plane*17.36)*515))%paint.length];
    const dir=i%2===0?-1:1;
    const angle=shutterOpening(rand()<.26?.215+rand()*1.06:rand()*.126,scale.x,pos.y,trimDepth);
    const u=dir*.5*scale.x*(Math.cos(angle)-1),v=.5*scale.x*Math.sin(angle);
    pos.x+=Math.cos(yaw)*u+Math.sin(yaw)*v;
    pos.z+=Math.cos(yaw)*v-Math.sin(yaw)*u;
    quat.setFromAxisAngle(T.Object3D.DEFAULT_UP,yaw-angle*dir);
    shutter.setMatrixAt(i,matrix.compose(pos,quat,scale));
    col.set(finish).lerp(dark,.063+rand()*.263).multiplyScalar(1.06+rand()*.48);
    shutter.setColorAt(i,col);
    casing.add(pos.x,pos.y,pos.z,scale.x+.02,scale.y+.018,.037,col,yaw-angle*dir);
    // Move the painted face clear of the wooden shutter body.
    pos.x+=Math.sin(yaw-angle*dir)*.022;pos.z+=Math.cos(yaw-angle*dir)*.022;
    shutter.setMatrixAt(i,matrix.compose(pos,quat,scale));
    const turn=yaw-angle*dir;
    if(pos.y<9.5)blades.add(pos.x,pos.y,pos.z,scale.x,scale.y,1,col,turn);
    if(pos.y<6.5)for(const dy of [-.39,.39]){
      const x=pos.x-dir*scale.x*.39*Math.cos(turn)+.041*Math.sin(turn);
      const z=pos.z+dir*scale.x*.39*Math.sin(turn)+.041*Math.cos(turn);
      hinge.add(x,pos.y+scale.y*dy,z,.137,.04,.016,0x473b31,turn);
      hinge.add(x-.062*dir*Math.cos(turn),pos.y+scale.y*dy,z+.062*dir*Math.sin(turn),.024,.082,.027,0x292c27,turn);
    }
  }
  for(let i=0;i<pane.count;i++){
    if(hidden.has(i)){pane.setMatrixAt(i,matrix.makeScale(0,0,0));continue}
    pane.getMatrixAt(i,matrix);matrix.decompose(pos,quat,scale);
    const yaw=Math.atan2(matrix.elements[8],matrix.elements[10]);
    const w=scale.x,h=scale.y;
    pane.getColorAt(i,col);
    pane.setColorAt(i,col.multiplyScalar(.5+rand()*.85));
    const box=(x:number,y:number,z:number,a:number,b:number,c:number,color:number)=>
      casing.add(pos.x+x*Math.cos(yaw)+z*Math.sin(yaw),pos.y+y,pos.z-x*Math.sin(yaw)+z*Math.cos(yaw),a,b,c,color,yaw);
    const retail=pos.y<1.63 && w>1.27;
    const deep=recesses.has(i);
    const stock=shops.get(i);
    details.window(pos,w,h,yaw,retail,deep,stock!==undefined);
    if(deep){
      matrix.elements[12]-=.303*Math.sin(yaw);
      matrix.elements[14]-=.303*Math.cos(yaw);
      pane.setMatrixAt(i,matrix);
      // A pair of gathered cloth panels hangs behind the fixed glazing bars.
      if(stock!==undefined){counters.add(pos,w,h,yaw,stock+3*i);shop[i]=1}
      if(stock===undefined && i%5!==0 && pos.y<10)for(const side of [-1,1]){
        const u=side*w*.354,z=-.237;
        const tint=[0xffe6c1,0xe4d4bd,0xd2b784,0xc2d0bb,0xb99980][(i>>1)%5];
        linen.add(pos.x+Math.cos(yaw)*u+Math.sin(yaw)*z,pos.y,
          pos.z-Math.sin(yaw)*u+Math.cos(yaw)*z,w*(.216+.028*(i%4)),h*.974,1,tint,yaw+(side===1?Math.PI:0));
      }
    }
    if(retail||stock!==undefined)continue;
    if(!deep)box(0,0,-.038,w+.14,h+.14,.06,0x483930);
    box(0,h*.5+.06,.022,w+.28,.123,.17,0xd9c29f);
    if(rand()<.36)box(0,h*.5+.147,.046,w+.4,.064,.26,0xe7d4b6);
    if(rand()<.211) {
      const ground=pos.y<2.9,projection=ground?.169:.31;
      box(0,-h*.5+.06,ground?.116:.17,w*.84,.17,ground?.14:.24,0x9a4c30);
      planter(pos.x+projection*Math.sin(yaw),pos.y-h*.5+.24,pos.z+projection*Math.cos(yaw),w*1.15,yaw);
    }
  }
  // Replace the old box flowers with sprays in the same planters.
  for(let i=0;i<trim.count;i++){
    trim.getMatrixAt(i,matrix);
    if(Math.abs(matrix.elements[5]-.15)<.001&&Math.abs(Math.hypot(matrix.elements[8],matrix.elements[10])-.14)<.001){
      matrix.decompose(pos,quat,scale);
      vines.trellis(pos,Math.atan2(matrix.elements[8],matrix.elements[10]),scale.x);
    }
    trim.getColorAt(i,col);const tint=col.getHex();
    if(tint===0xb85534&&matrix.elements[13]<2){
      matrix.decompose(pos,quat,scale);
      // Keep the terracotta box over the original 22 cm stone sill.
      pos.x-=.065*Math.sin(Math.atan2(matrix.elements[8],matrix.elements[10]));
      pos.z-=.065*Math.cos(Math.atan2(matrix.elements[8],matrix.elements[10]));
      scale.z=.165;trim.setMatrixAt(i,matrix.compose(pos,quat,scale));
    }
    if(tint!==0x59933f && tint!==0xe9414b)continue;
    trim.getMatrixAt(i,matrix);matrix.decompose(pos,quat,scale);
    if(tint===0x59933f){
      const yaw=Math.atan2(matrix.elements[8],matrix.elements[10]);
      const depth=pos.y<2?-.047:.14;
      planter(pos.x+depth*Math.sin(yaw),pos.y+.08,pos.z+depth*Math.cos(yaw),scale.x*1.3,yaw);
    }
    trim.setMatrixAt(i,matrix.makeScale(0,0,0));
  }
  const inn=parent.getObjectByName("Locanda");
  if(inn){
    inn.updateMatrix();
    for(const [i,x] of [-4.171,-.835,2.504].entries()){
      const p=new T.Vector3(x,4.765,1.267).applyMatrix4(inn.matrix);
      vines.windowBox(p,inn.rotation.y,i);
    }
  }
  pane.geometry.setAttribute("showcase",new T.InstancedBufferAttribute(shop,1));
  vines.finish(parent);
  counters.finish();
  details.finish();
  blades.finish(parent,"Joinery · louvres",false);
  hinge.finish(parent,"Joinery · hinge pins",false);
  linen.finish(parent,"Joinery · folded linen",false);
  casing.finish(parent,"Joinery · shutter backs and mouldings");
  blooms.finish(parent,"Geraniums",false);
}
