import type { HarborMap } from "./types";

// Sweep the camera along its horizontal boom. Testing only the centre ray can
// put the near plane inside a shutter when looking almost parallel to a facade.
export function cameraWalls(map:HarborMap) {
  const radius=.53;
  const walls=map.buildings.map(({footprint,h})=>{
    const xs=footprint.map(p=>p[0]),zs=footprint.map(p=>p[1]);
    return {h, minX:Math.min(...xs)-radius,maxX:Math.max(...xs)+radius,
      minZ:Math.min(...zs)-radius,maxZ:Math.max(...zs)+radius,
      edges:footprint.map(([x,z],i)=>{
        const [bx,bz]=footprint[(i+1)%footprint.length];
        const length=Math.hypot(bx-x,bz-z)||1;
        return {x,z,length,dx:(bx-x)/length,dz:(bz-z)/length};
      })};
  });
  // Furniture uses the same XZ segments as locomotion. Keep its vertical
  // clearance separate, so a high camera can still look over a seat or rail.
  const scenery=(map.collision?.fixtures??[]).flatMap(([[x,z],[bx,bz],width,id])=>{
    const span=Math.hypot(bx-x,bz-z);
    const dx=(bx-x)/(span||1),dz=(bz-z)/(span||1);
    const bound=(r:number,h:number,seat=false)=>({x,z,bx,bz,dx,dz,span,r:r+.145,h:h+.1,seat});
    if(id==="fountain")return [bound(width,.82),bound(1.12,3.31)];
    if(id==="agency")return [bound(.18,4.55)];
    if(id.endsWith("-table"))return [bound(width,1.27)];
    if(id && id!=="east-planter")return [bound(width,1.04,true)];
    // The market cart, tripod and dock mailbag use unnamed map fixtures.
    if(span && width>.5)return [bound(width+.064,2.45)];
    if(width===.48)return [bound(.59,1.76)];
    if(width===.23)return [bound(width,1.05)];
    return [];
  });
  return (x:number,z:number,ux:number,uz:number,limit:number,rise:number,eye=1.07)=>{
    let closest=limit;
    for(const wall of walls){
      if(wall.maxX<x-closest||wall.minX>x+closest||wall.maxZ<z-closest||wall.minZ>z+closest)continue;
      for(const e of wall.edges){
        const px=x-e.x,pz=z-e.z;
        const side=px*e.dz-pz*e.dx, speed=ux*e.dz-uz*e.dx;
        // Side of the swept disk against the face, then the rounded endpoint.
        if(side*speed<0){
          const t=Math.max(0,(Math.sign(side)*radius-side)/speed);
          const along=(px+t*ux)*e.dx+(pz+t*uz)*e.dz;
          if(t<closest && along>=0 && along<=e.length && eye+rise*t<wall.h+.18)closest=t;
        }
        const forward=-(px*ux+pz*uz);
        if(forward<=0 || forward>closest+radius)continue;
        const det=radius**2-(px*uz-pz*ux)**2;
        if(det<0)continue;
        const t=Math.max(0,forward-Math.sqrt(det));
        if(t<closest && eye+rise*t<wall.h+.18)closest=t;
      }
    }
    for(const s of scenery){
      const px=x-s.x,pz=z-s.z;
      if(Math.abs(px)>closest+s.r+s.span||Math.abs(pz)>closest+s.r+s.span)continue;
      // Intersect the boom's height interval with a capsule (strip + end caps).
      const low=rise<0?Math.max(0,(s.h-eye)/rise):0;
      const high=rise>0?Math.min(closest,(s.h-eye)/rise):closest;
      if(high<low || (rise===0 && eye>s.h))continue;
      const u=px*s.dx+pz*s.dz;
      const a=Math.max(0,Math.min(s.span,u));
      if(s.seat && (px-s.dx*a)**2+(pz-s.dz*a)**2<s.r*s.r)continue;
      if(s.span){
        const v=px*s.dz-pz*s.dx;
        const du=ux*s.dx+uz*s.dz,dv=ux*s.dz-uz*s.dx;
        let enter=low,exit=high;
        if(Math.abs(du)<1e-9){
          if(u<0||u>s.span)exit=-1;
        }else{
          const t=-u/du,b=(s.span-u)/du;
          enter=Math.max(enter,Math.min(t,b));exit=Math.min(exit,Math.max(t,b));
        }
        if(Math.abs(dv)<1e-9){
          if(Math.abs(v)>s.r)exit=-1;
        }else{
          const t=(-s.r-v)/dv,b=(s.r-v)/dv;
          enter=Math.max(enter,Math.min(t,b));exit=Math.min(exit,Math.max(t,b));
        }
        if(enter<=exit)closest=Math.min(closest,enter);
      }
      for(let end=0;end<=(s.span?1:0);end++){
        const ax=end?x-s.bx:px,az=end?z-s.bz:pz;
        const forward=-(ax*ux+az*uz),det=s.r*s.r-(ax*uz-az*ux)**2;
        if(det<0)continue;
        const half=Math.sqrt(det),t=Math.max(low,forward-half);
        if(t<=Math.min(high,forward+half))closest=Math.min(closest,t);
      }
    }
    return closest;
  };
}
