import { BufferAttribute, BufferGeometry, SkinnedMesh, type Object3D } from "three";

const cache=new WeakMap<BufferGeometry,Promise<BufferGeometry|null>>();
const pending=new Map<number,(indices:Uint32Array|null)=>void>();
let worker:Worker|undefined, sequence=0;
function reducer() {
  if(worker)return worker;
  worker=new Worker(new URL("./simplify.worker.ts",import.meta.url),{type:"module"});
  worker.onmessage=({data})=>{
    pending.get(data.id)?.(data.indices);
    pending.delete(data.id);
  };
  worker.onerror=()=>{
    worker?.terminate();
    worker=undefined;
    pending.forEach(resolve=>resolve(null));
    pending.clear();
  };
  return worker;
}

export function distantGeometry(source:BufferGeometry) {
  const saved=cache.get(source);
  if(saved)return saved;
  const task=new Promise<BufferGeometry|null>(resolve=>{
    const p=source.getAttribute("position"), idx=source.index;
    if(!p || p.itemSize!==3 || !idx || idx.count<6000 || source.groups.length ||
       typeof Worker==="undefined")return resolve(null);
    const id=++sequence;
    try {
      // Transfer private copies only. The live GLB may be used in another scene.
      // The shipped GLBs pack positions, UVs and joints in a 68-byte stride.
      // Use accessors so padding and unrelated attributes never enter the reducer.
      const positions=new Float32Array(p.count*3),indices=new Uint32Array(idx.array);
      for(let i=0;i<p.count;i++){
        positions[3*i]=p.getX(i);
        positions[3*i+1]=p.getY(i);
        positions[3*i+2]=p.getZ(i);
      }
      pending.set(id,smaller=>{
        if(!smaller?.length || smaller.length>=idx.count)return resolve(null);
        const low=new BufferGeometry();
        for(const key of Object.keys(source.attributes))low.setAttribute(key,source.attributes[key]);
        low.morphAttributes=source.morphAttributes;
        low.morphTargetsRelative=source.morphTargetsRelative;
        low.setIndex(new BufferAttribute(smaller,1));
        low.boundingBox=source.boundingBox;
        low.boundingSphere=source.boundingSphere;
        resolve(low);
      });
      reducer().postMessage({id,positions,indices},[positions.buffer,indices.buffer]);
    } catch {
      pending.delete(id);
      resolve(null);
    }
  });
  cache.set(source,task);
  return task;
}

export function actorDetail(root:Object3D) {
  const parts:{mesh:SkinnedMesh;full:BufferGeometry;far:BufferGeometry}[]=[];
  let distant=false,alive=true;
  root.traverse(mesh=>{
    if(!(mesh instanceof SkinnedMesh))return;
    const full=mesh.geometry;
    void distantGeometry(full).then(far=>{
      if(!far||!alive)return;
      parts.push({mesh,full,far});
      if(distant)mesh.geometry=far;
    });
  });
  return {
    update(distanceSquared:number,threshold:number) {
      const next=distanceSquared>(threshold+(distant?-2:2))**2;
      if(next!==distant){
        distant=next;
        for(const part of parts)part.mesh.geometry=next?part.far:part.full;
      }
      return distant;
    },
    dispose(){
      alive=false;
      for(const part of parts)part.mesh.geometry=part.full;
    }
  };
}
