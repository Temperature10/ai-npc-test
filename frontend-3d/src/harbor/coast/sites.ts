import * as T from "three";
import type { HarborMap, Pair } from "../types";

// Offsets are relative to the playable landmark. The circle remains the
// interaction point. All raised fixtures stand outside the walkable cells.
export function piazzaSites(map: HarborMap) {
  const {agency, fountain} = map.landmarks;
  const office = {x:agency.x-8.60,z:agency.z-11.14,yaw:.864};
  const pool = {x:fountain.x-3.8,z:fountain.z+3.9};
  const c=Math.cos(office.yaw), s=Math.sin(office.yaw);
  function at(u:number,v:number):Pair {
    return [office.x+c*u+s*v,office.z-s*u+c*v];
  }
  const footprint=[at(-3.22,-1.55),at(3.22,-1.55),at(3.22,1.72),at(-3.22,1.72)];
  const column:Pair[]=Array.from({length:12},(_,i)=>
    [pool.x+1.09*Math.cos(i*Math.PI/6),pool.z+1.09*Math.sin(i*Math.PI/6)]);
  return {office,pool,footprint,at,column};
}

// The independent map demo shares primitives between the tables, fountain,
// lamps and boats. Compact just the superseded props in this client's copy.
export function preparePiazza(town:T.Group,map:HarborMap) {
  const {office,pool} = piazzaSites(map);
  const c=Math.cos(office.yaw),s=Math.sin(office.yaw);
  function replaced(x:number,y:number,z:number) {
    if((x-pool.x)**2+(z-pool.z)**2 < 2.95**2)return true;
    const dx=x-office.x,dz=z-office.z;
    return y<4.1 && Math.abs(c*dx-s*dz)<4.11 && Math.abs(s*dx+c*dz)<2.54;
  }
  const m=new T.Matrix4(),col=new T.Color();
  const group=town.getObjectByName("Portofino · waterfront")!;
  const planter=map.collision?.fixtures.find(f=>f[3]==="east-planter")?.[0];
  for(const mesh of group.children){
    if(mesh instanceof T.InstancedMesh){
      let kept=0;
      for(let i=0;i<mesh.count;i++){
        mesh.getMatrixAt(i,m);
        const e=m.elements;
        if(replaced(e[12],e[13],e[14]))continue;
        // Leave the east bench armrest clear. Move the pot and its foliage
        // together, without touching the shared promenade demo or deck boards.
        if(planter && / · (pot|leaf|disc)$/.test(mesh.name)
          && (e[12]-113)**2+(e[14]-146.7)**2<.31**2 && e[13]<1.2){
          e[12]+=planter[0]-113;
          e[14]+=planter[1]-146.7;
        }
        mesh.getColorAt(i,col);
        mesh.setMatrixAt(kept,m);
        mesh.setColorAt(kept++,col);
      }
      mesh.count=kept;
    }else if(mesh instanceof T.Mesh){
      const p=mesh.geometry.attributes.position,indices=[];
      for(let i=0;i<p.count;i+=3){
        if(!replaced(p.getX(i),p.getY(i),p.getZ(i)))indices.push(i,i+1,i+2);
      }
      mesh.geometry.setIndex(indices);
    }
  }
}

// The maps have metre units. Pick the existing gable at the back of the
// square and follow its wall normal. No street-level geometry or new lot.
export function towerSite(map:HarborMap) {
  const house=map.buildings.find(b=>b.id==="200437576");
  if(!house || house.footprint.length<15)return;
  const [x,z]=house.footprint[13], [u,v]=house.footprint[14];
  const angle=Math.atan2(v-z,x-u);
  return {x:(x+u)/2-Math.sin(angle)*3.95,y:house.h-.12,z:(z+v)/2-Math.cos(angle)*3.95,angle};
}

// Replace only the parts of the freestanding planters. Tableware, lamps and
// tree trunks share the same geometry pools in the independent map demo.
export type Planter = { x:number; z:number; tree:boolean };
export function collectPlanters(town:T.Group) {
  const waterfront=town.getObjectByName("Portofino · waterfront")!;
  const pots=waterfront.getObjectByName("promenade · pot") as T.InstancedMesh;
  const m=new T.Matrix4(), col=new T.Color();
  const sites:Planter[]=[];
  for(let i=0;i<pots.count;i++){
    pots.getMatrixAt(i,m);
    const e=m.elements;
    if(Math.abs(e[13]-.29)<.001 && Math.abs(e[5]-.6)<.001)
      sites.push({x:e[12],z:e[14],tree:false});
  }
  const within=(x:number,z:number,r:number)=>sites.find(p=>(p.x-x)**2+(p.z-z)**2<r*r);
  const fruits=waterfront.getObjectByName("promenade · fruit") as T.InstancedMesh;
  for(let i=0;i<fruits.count;i++){
    fruits.getMatrixAt(i,m);
    const e=m.elements;
    if(Math.abs(e[13]-2.42)>.001)continue;
    const site=within(e[12],e[14],.01);
    if(site)site.tree=true;
  }
  for(const kind of ["pot","disc","leaf","fruit","post"]){
    const mesh=waterfront.getObjectByName("promenade · "+kind) as T.InstancedMesh;
    let kept=0;
    for(let i=0;i<mesh.count;i++){
      mesh.getMatrixAt(i,m);
      const e=m.elements, y=e[13];
      const small=(kind==="pot"||kind==="disc") && y<.65 && within(e[12],e[14],.01);
      const plant=kind==="leaf" && y<1.1 && within(e[12],e[14],.3);
      const crown=kind==="post" ? y>1.31&&y<1.85&&within(e[12],e[14],.26)
        : (kind==="leaf"||kind==="fruit") && y>1.6&&y<2.43&&within(e[12],e[14],.75);
      if(small||plant||crown&&crown.tree)continue;
      mesh.getColorAt(i,col);
      mesh.setMatrixAt(kept,m);
      mesh.setColorAt(kept++,col);
    }
    mesh.count=kept;
    mesh.boundingSphere=null;
  }
  return sites;
}
