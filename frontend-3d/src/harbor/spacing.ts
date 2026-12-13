import type { HarborMap, Pair, Point } from "./types";

// The server sends the same ground-level dimensions used for its swept tests.
// Correct small chord cuts between snapshots and the last 25 ms of prediction.
// No mesh traversal, additional draw calls or changes to the server route.
type Segment = {x:number; z:number; dx:number; dz:number; length2:number; reach:number; id:string};
export type SceneryGuard = (p:Point, seat?:string, testOnly?:boolean)=>boolean;

export function sceneryGuard(map:HarborMap):SceneryGuard {
  if (!map.collision) return ()=>true;
  const {radius,trim,fixtures}=map.collision;
  const bins = new Map<string, Segment[]>();
  const bin=(v:number)=>Math.floor(v/4);
  const add=([x,z]:Pair,[u,v]:Pair,width:number,id="")=>{
    const dx=u-x, dz=v-z, reach=width+radius;
    const segment={x,z,dx,dz,reach,id,length2:dx*dx+dz*dz};
    for(let i=bin(Math.min(x,u)-reach); i<=bin(Math.max(x,u)+reach); i++) {
      for(let j=bin(Math.min(z,v)-reach); j<=bin(Math.max(z,v)+reach); j++) {
        const key=i+","+j;
        const group=bins.get(key);
        if(group)group.push(segment);
        else bins.set(key,[segment]);
      }
    }
  };
  for(const {footprint} of map.buildings){
    footprint.forEach((a,i)=>add(a,footprint[(i+1)%footprint.length],trim));
  }
  for(const [a,b,width,id] of fixtures)add(a,b,width,id);
  return (p,seat,testOnly=false)=>{
    const group=seat?.slice(0,-2);
    for(let pass=0;pass<4;pass++){
      const local=bins.get(bin(p.x)+","+bin(p.z));
      if(!local)break;
      let moved=false;
      for(const s of local){
        if(seat && (s.id===seat || s.id===group))continue;
        const reach=seat && s.id===group+"-table" ? s.reach-radius+.36 : s.reach;
        const x=p.x-s.x,z=p.z-s.z;
        const t=s.length2 ? Math.min(1,Math.max(0,(x*s.dx+z*s.dz)/s.length2)) : 0;
        const dx=x-s.dx*t,dz=z-s.dz*t,d2=dx*dx+dz*dz;
        if(d2>=reach*reach-1e-8)continue;
        if(testOnly)return false;
        const k=reach/(Math.sqrt(d2)||1)-1;
        p.x+=d2 ? k*dx : reach;
        p.z+=k*dz;
        moved=true;
      }
      if(!moved)break;
    }
    return true;
  };
}


// Player snapshots arrive every 50 ms, residents every 200 ms. Correct only the
// interpolated mesh transforms, never ActorTrack.pose or the chase camera.
export type RenderedResident = {position: Point; moving: boolean; seated?: boolean};
type Ground = Pick<HarborMap, "bounds" | "grid">;
const gap = .94;

function shift(map: Ground, actor: RenderedResident, dx: number, dz: number, guard?: SceneryGuard) {
  if(actor.seated)return false;
  const p=actor.position;
  const x = p.x + dx, z = p.z + dz;
  const [x0, z0] = map.bounds;
  if (map.grid[Math.round(z) - z0]?.[Math.round(x) - x0] !== ".") return false;
  if(guard && !guard({x,z},undefined,true))return false;
  p.x = x;
  p.z = z;
  return true;
}

export function spaceResidents(map: Ground, player: Readonly<Point>, residents: RenderedResident[], guard?: SceneryGuard) {
  // Separate pairs again only if a correction could have affected a third body.
  for (let pass = 0; pass < 5; pass++) {
    let changed = false;
    for (let i = 0; i < residents.length; i++) {
      const a = residents[i];
      for (let j = 0; j <= i; j++) {
        const b = j === i ? undefined : residents[j];
        const anchor = b?.position ?? player;
        const dx = a.position.x - anchor.x, dz = a.position.z - anchor.z;
        const d2 = dx * dx + dz * dz;
        if (d2 >= gap * gap - 1e-8) continue;
        const d = Math.sqrt(d2);
        const x = d ? dx * (gap - d) / d : gap;
        const z = d ? dz * (gap - d) / d : 0;
        // Pin the player. Prefer moving the walking mesh over a standing one.
        const share = !b ? 1 : a.moving === b.moving ? .5 : a.moving ? 1 : 0;
        const moved = share > 0 && shift(map, a, x * share, z * share, guard);
        const rest = moved ? 1 - share : 1;
        const movedB = b && rest > 0 && shift(map, b, -x * rest, -z * rest, guard);
        if (moved || movedB) changed = true;
        else if (!share && shift(map, a, x, z, guard)) changed = true;
      }
    }
    if (!changed || residents.length === 1) break;
  }
}
