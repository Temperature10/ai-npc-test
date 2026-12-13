import type { HarborMap,Pair } from "../types";

// Project the outer endpoints of every walkable row and the real facades
// onto the ridge direction. This also bounds every point between endpoints.
// Leave room for the camera boom, canted tree cards and vertex jitter.
export function ridgeEnvelope(map:Pick<HarborMap,"grid"|"bounds"|"buildings">){
  const [x0,z0]=map.bounds;
  const points:Pair[]=map.buildings.flatMap(b=>b.footprint);
  map.grid.forEach((row,j)=>{
    const left=row.indexOf(".");
    if(left!==-1)points.push([x0+left,z0+j],[x0+row.lastIndexOf("."),z0+j]);
  });
  return (dx:number,dz:number)=>{
    let farthest=0;
    for(let i=0;i<points.length;i++){
      const p=points[i];
      farthest=Math.max(farthest,dx*p[0]+dz*p[1]);
    }
    return farthest+39;
  };
}
