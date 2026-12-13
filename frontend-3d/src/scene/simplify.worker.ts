import { MeshoptSimplifier } from "meshoptimizer/meshopt_simplifier.module.js";

// Meshoptimizer returns a subset of the original vertices. This keeps UVs,
// bone indices and weights aligned with the full mesh under every animation.
self.onmessage=async({data}:{data:{id:number;indices:Uint32Array;positions:Float32Array}})=>{
  const {id,indices,positions}=data;
  try {
    await MeshoptSimplifier.ready;
    const triangles=Math.max(1000,Math.floor(indices.length/3*.32));
    const [result]=MeshoptSimplifier.simplify(indices,positions,3,triangles*3,.008);
    self.postMessage({id,indices:result},{transfer:[result.buffer as ArrayBuffer]});
  } catch {
    self.postMessage({id,indices:null});
  }
};
