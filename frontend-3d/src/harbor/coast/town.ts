import * as T from "three";
import { addPromenade } from "./promenade.js";
import type { HarborMap } from "../types";
import { flags } from "./linen";
import { morning, stalls } from "./portLife";
import { riviera } from "./riviera";
import { facades } from "./facades";
import { landscape } from "./landscape";
import { garden } from "./garden";
import type { RainMirror } from "./rain";
import { paving } from "./paving";
import { Batch, random, SEA_LEVEL, SUN, surface } from "./shared";
import { preparePiazza, piazzaSites, collectPlanters } from "./sites";
import { agency } from "./agency";
import { fountain } from "./fountain";
import { berthPose } from "./Launches";

function landing(parent:T.Group,map:HarborMap) {
  const posts=new Batch(new T.CylinderGeometry(.5,.53,1,20),
    new T.MeshStandardMaterial({roughness:.44,metalness:.48}));
  const cord=new Batch(new T.CylinderGeometry(.5,.5,1,8),new T.MeshLambertMaterial());
  const {x,z}=map.landmarks.pier;
  const a=new T.Vector3(x+1.68,.39,z-3.47);
  const b=new T.Vector3();
  const segment=(p:T.Vector3,v:T.Vector3,w:number,batch:Batch,color:number)=>{
    const d=v.clone().sub(p),length=d.length();
    const rot=new T.Quaternion().setFromUnitVectors(T.Object3D.DEFAULT_UP,d.normalize());
    batch.matrix(new T.Matrix4().compose(p.clone().lerp(v,.5),rot,new T.Vector3(w,length,w)),color);
  };
  for(const [cx,cz] of [[a.x,a.z]]){
    for(const [y,r,h,color] of [[.15,.45,.066,0x222c2e],[.23,.27,.18,0x37403f],[.32,.26,.16,0x263434],
        [.41,.34,.045,0xb89554],[.445,.36,.049,0x222e31],[.468,.27,.014,0x485457]]){
      posts.add(cx,y,cz,r,h,r,color);
    }
    for(let i=0;i<6;i++){
      const ang=i*Math.PI/3+.13;
      posts.add(cx+.183*Math.sin(ang),.187,cz+.183*Math.cos(ang),.038,.021,.038,0xaa935b);
    }
  }
  let previous=a;
  for(let i=0;i<=94;i++){
    const t=i/94,ang=t*Math.PI*7;
    const pt=new T.Vector3(a.x+.147*Math.cos(ang),.355-.115*t,a.z+.147*Math.sin(ang));
    if(i)segment(previous,pt,.038,cord,0xba9765);
    previous=pt;
  }
  posts.finish(parent,"Pier · cast iron");
  cord.finish(parent,"Pier · coiled hemp");
  const line=new T.InstancedMesh(new T.CylinderGeometry(.5,.5,1,8),
    new T.MeshStandardMaterial({color:0xb89d78,roughness:.87}),24);
  line.instanceMatrix.setUsage(T.DynamicDrawUsage);
  line.name="Gozzo · hawser";
  line.receiveShadow=true;
  parent.add(line);
  const start=previous,boat=new T.Object3D(),piece=new T.Object3D();
  const pt=new T.Vector3(),last=new T.Vector3(),dir=new T.Vector3();
  const bow=(t:number)=>b.set(2.731,1.074,0).applyMatrix4(berthPose(boat,0,t));
  // Constant rope length. For a shallow parabola slack ≈ 8*sag²/(3*span).
  const length=start.distanceTo(bow(0))+.115;
  function moor(t:number,x:number,z:number){
    if((x-a.x)**2+(z-a.z)**2>65**2)return;
    const span=start.distanceTo(bow(t));
    const sag=Math.sqrt(.375*span*Math.max(.002,length-span));
    last.copy(start);
    for(let i=0;i<line.count;i++){
      const u=(i+1)/line.count;
      pt.lerpVectors(start,b,u);
      pt.y-=4*sag*u*(1-u);
      dir.subVectors(pt,last);
      piece.position.lerpVectors(last,pt,.5);
      piece.scale.set(.033,dir.length()+.001,.033);
      piece.quaternion.setFromUnitVectors(T.Object3D.DEFAULT_UP,dir.normalize());
      piece.updateMatrix();line.setMatrixAt(i,piece.matrix);
      last.copy(pt);
    }
    line.instanceMatrix.needsUpdate=true;
  }
  moor(0,x,z);
  line.computeBoundingSphere();
  line.boundingSphere!.radius+=.5;
  return moor;
}

function marina(parent:T.Group) {
  // The original rigging, decks and cafe furniture share draw calls. Locate
  // hulls from the cabin shape, so their trim follows the new water level too.
  const objects=parent.getObjectByName("Portofino · waterfront")!;
  const blocks=objects.getObjectByName("promenade · block") as T.InstancedMesh;
  const pos=new T.Vector3(),q=new T.Quaternion(),size=new T.Vector3(),m=new T.Matrix4();
  const hulls:T.Vector3[]=[];
  const colPlank=new T.Color();
  const planks=new Batch(new T.BoxGeometry(),new T.MeshStandardMaterial({
    map:surface("wood_planks"),normalMap:surface("wood_planks",true),normalScale:new T.Vector2(.46,.46),roughness:.72
  }));
  const lines=new Batch(new T.CylinderGeometry(.5,.5,1,6),new T.MeshStandardMaterial({color:0xb2b6aa,metalness:.42,roughness:.34}));
  for(let i=0;i<blocks.count;i++) {
    blocks.getMatrixAt(i,m);m.decompose(pos,q,size);
    if(Math.abs(size.x/size.y-5)<.01 && Math.abs(size.z/size.y-3.02)<.01){
      const k=size.y*2;
      const center=new T.Vector3(.61*k,0,0).applyQuaternion(q).add(pos);
      hulls.push(center);
      const point=(x:number,y:number,z:number)=>new T.Vector3(x*k,y*k+SEA_LEVEL,z*k)
        .applyQuaternion(q).add(new T.Vector3(center.x,0,center.z));
      for(const side of [-1,1]){
        let last:T.Vector3|undefined;
        for(const [x,w,y] of [[-2.9,.69,.67],[-1.9,1.02,.62],[-.5,1.1,.63],[1.15,.92,.69],[2.6,.48,.84],[3.52,0,1.03]]){
          const a=point(x,y-.08,side*w),b=point(x,y+.32,side*w);
          for(const start of last?[last,a]:[a]){
            const dir=b.clone().sub(start);
            const rot=new T.Quaternion().setFromUnitVectors(T.Object3D.DEFAULT_UP,dir.clone().normalize());
            lines.matrix(new T.Matrix4().compose(start.clone().lerp(b,.5),rot,new T.Vector3(.023,dir.length(),.023)),0xffffff);
          }
          last=b;
        }
      }
    }
    if(Math.abs(size.x-2.22)<.002 && size.z<.13 && pos.y<1.18){
      // Preserve the seat, back and rail geometry used by the sit animations.
      blocks.getColorAt(i,colPlank);
      planks.matrix(m,colPlank.lerp(new T.Color(0xffd7aa),.43));
      blocks.setMatrixAt(i,m.makeScale(0,0,0));
    }
    if(pos.y<0 && size.z>3 && size.y<.12){
      // One plank per instance, with the grain along the jetty.
      const yaw=Math.atan2(m.elements[8],m.elements[10]);
      planks.add(pos.x,pos.y,pos.z,size.z,size.y,size.x,0xfff6e3,yaw+Math.PI/2);
      blocks.setMatrixAt(i,m.makeScale(0,0,0));
    }
  }
  const aboard=(x:number,z:number)=>hulls.some(b=>(b.x-x)**2+(b.z-z)**2<5**2);
  const col=new T.Color();
  for(const part of objects.children) {
    if(part instanceof T.InstancedMesh) {
      for(let i=0;i<part.count;i++) {
        part.getMatrixAt(i,m);pos.setFromMatrixPosition(m);
        if(aboard(pos.x,pos.z)){
          m.elements[13]+=SEA_LEVEL;
          part.setMatrixAt(i,m);
        }
        part.getColorAt(i,col);
        part.setColorAt(i,col.offsetHSL(0,-.19,-.04));
      }
    } else if(part instanceof T.Mesh) {
      const p=part.geometry.attributes.position,c=part.geometry.attributes.color;
      for(let i=0;i<p.count;i++){
        const boat=aboard(p.getX(i),p.getZ(i));
        if(boat)p.setY(i,p.getY(i)+SEA_LEVEL-(p.getY(i)===Math.fround(-.011) ? .08 : 0));
        col.fromBufferAttribute(c,i).offsetHSL(0,-.21,-.04);
        c.setXYZ(i,col.r,col.g,col.b);
      }
    }
  }
  lines.finish(parent,"Sailing rails");
  planks.finish(parent,"Teak · piers and benches");
  const compass=parent.getObjectByName("Compass rose") as T.Mesh<T.PlaneGeometry,T.MeshStandardMaterial>;
  const inlay=surface("cobblestone_floor_08");
  compass.material.onBeforeCompile=s=>{
    s.uniforms.inlay={value:inlay};
    s.fragmentShader="uniform sampler2D inlay;\n"+s.fragmentShader.replace("#include <map_fragment>",`
      #include <map_fragment>
      vec3 joint=texture2D(inlay,(vMapUv-.5)*(6.2/2.68)+vec2(-30.05,-13.)/2.68).rgb;
      diffuseColor.rgb=mix(diffuseColor.rgb*(.32+joint*1.8),joint,.42);
    `);
  };
  compass.material.addEventListener("dispose",()=>inlay.dispose());
}

export function townScene(map:HarborMap,kit:T.Object3D,props:T.Object3D,custom:T.Object3D,trees:T.Object3D,mirror:RainMirror) {
  const town=new T.Group();
  const [x0,z0]=map.bounds;
  const walkable=(x:number,z:number)=>map.grid[Math.round(z)-z0]?.[Math.round(x)-x0]===".";
  const {green,bake,shadeTree}=paving(town,map,mirror);
  const street=addPromenade(town,map,random(794),walkable);
  street.finish();
  preparePiazza(town,map);
  const pots=collectPlanters(town);
  const sites=stalls(town,map);
  const updateWater=fountain(town,map,mirror);
  const updateClock=agency(town,map);
  const {office}=piazzaSites(map);
  marina(town);
  const moor=landing(town,map);
  const wind={value:0};
  flags(town,wind);
  facades(town,map,wind,custom);
  const sway=landscape(town,map,green,(x,z)=>!street.occupied(x,z) && Math.hypot(x-office.x,z-office.z)>5,walkable,trees,shadeTree);
  garden(town,green,pots);
  bake();
  const animateMarket=morning(town,props,map,sites);
  const updateFields=riviera(town,kit,map,pots,green);
  const updateGarden=(t:number,x:number,z:number,detail:number,stamp:string)=>{
    wind.value=t;moor(t,x,z);sway(t,x,z,detail);animateMarket(t);updateFields(t,x,z,detail,stamp);
  };
  const sun=new T.DirectionalLight(0xffe4c3,3.41);
  sun.position.copy(SUN).multiplyScalar(315);
  sun.castShadow=true;
  sun.shadow.mapSize.setScalar(4096);
  // Reuse the near-town shadow atlas between neighbourhoods. Move both
  // target and source by the same vector to keep sun and actor shadows aligned.
  Object.assign(sun.shadow.camera,{left:-56,right:56,top:56,bottom:-56,near:20,far:624});
  sun.shadow.normalBias=.018;
  sun.shadow.bias=-.000018;
  sun.shadow.radius=1.25;
  town.add(sun,sun.target,new T.HemisphereLight(0xc6dfff,0xf2c79d,1.41));
  const followSun=(camera:T.Camera)=>{
    const {x,z}=camera.position;
    if((sun.target.position.x-x)**2+(sun.target.position.z-z)**2<19**2)return false;
    sun.target.position.set(x,0,z);
    sun.position.copy(SUN).multiplyScalar(315).add(sun.target.position);
    return true;
  };
  return {town,updateWater,updateClock,updateGarden,followSun};
}
