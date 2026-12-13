import * as T from "three";
import { GLTFLoader } from "three-stdlib";
import { harborLead } from "./avatar";
import { finishPortrait } from "./portraitFinish";

type Skin=T.SkinnedMesh<T.BufferGeometry,T.MeshStandardMaterial>;
const loader=new GLTFLoader();
const root="/3d/assets/harbor/atelier/";

// Only the harbour starts these two requests, while the map is loading.
// Hand ownership of each loaded GLB to one rig so disposal stays local.
const arriving=new Map<string,Promise<Awaited<ReturnType<typeof loader.loadAsync>>|null>>();
export function prepareArrival(){
  for(const id of [harborLead,"pompom"]){
    if(!arriving.has(id))arriving.set(id,loader.loadAsync(root+id+".glb").catch(()=>null));
  }
}
async function portraitAsset(id:string){
  const request=arriving.get(id);
  arriving.delete(id);
  return (await request)??loader.loadAsync(root+id+".glb");
}

function findSkin(rig:T.Object3D){
  let result:Skin|undefined;
  rig.traverse(m=>{
    if(m instanceof T.SkinnedMesh && m.material instanceof T.MeshStandardMaterial)result=m as Skin;
  });
  return result;
}

// The close mesh borrows the playing skeleton. No mixer reset, duplicate actors
// or second draw call when switching levels of detail. The base GLBs stay cached.
export function closePortrait(rig:T.Object3D,id:string) {
  const base=findSkin(rig);
  if(!base)return;
  const original=base.geometry, regular=base.material;
  let near:Skin|undefined, detail:T.MeshStandardMaterial|undefined;
  let motion:ReturnType<typeof finishPortrait>|undefined;
  let pending=false, disposed=false, failed=false, active=false, away=0;
  const turnOff=()=>{
    if(!active)return;
    active=false;
    if(base.geometry===near?.geometry)base.geometry=original;
    base.material=regular;
  };
  const release=()=>{
    turnOff();
    if(!near)return;
    near.geometry.dispose();
    const mat=near.material;
    for(const map of new Set([mat.map,mat.normalMap,mat.roughnessMap,mat.metalnessMap])){
      map?.dispose();
      map?.image?.close?.();
    }
    near.skeleton.dispose();
    mat.dispose();
    detail?.dispose();
    detail=near=motion=undefined;
  };
  const load=async()=>{
    pending=true;
    try {
      const asset=await portraitAsset(id);
      near=findSkin(asset.scene);
      if(!near)throw Error("Missing detail skin");
      if(disposed){release();return}
      const sourceVertices=asset.parser.json.asset.extras?.sourceVertices;
      if(sourceVertices!==original.attributes.position.count ||
         near.skeleton.bones.length!==base.skeleton.bones.length ||
         near.skeleton.bones.some((bone,i)=>bone.name!==base.skeleton.bones[i].name)){
        throw Error("Original rig and detail mesh do not match");
      }
      detail=near.material.clone();
      for(const t of [detail.map,detail.normalMap,detail.roughnessMap]){
        if(t)t.anisotropy=4;
      }
      near.geometry.computeBoundingBox();
      motion=finishPortrait(detail,regular,id,near.geometry.boundingBox!.max.y);
    } catch (e) {
      release();
      failed=true;
      if(!disposed)console.warn("Using original character model",id,e);
    } finally {pending=false}
  };
  return {
    update(d2:number,limit:number,dt:number,pace:number) {
      if(disposed || failed)return;
      if(!limit || d2>(limit+(active?1.6:0))**2){
        turnOff();
        // Retain a loaded mesh on short turns. Don't accumulate a town's worth
        // of high-resolution textures after walking to a different district.
        away+=dt;
        if(!limit || away>7)release();
        return;
      }
      away=0;
      if(!near && !pending)void load();
      if(near && detail){
        base.geometry=near.geometry;
        base.material=detail;
        motion?.(dt,pace);
        active=true;
      }
    },
    dispose(){disposed=true;release()}
  };
}
