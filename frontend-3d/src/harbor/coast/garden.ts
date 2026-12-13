import * as T from "three";
import { Batch, canvas, painted, random } from "./shared";
import type { Planter } from "./sites";

// Ground darkening from roots and stonework, independent of the long sun shadow.
export function garden(town:T.Group,green:(x:number,z:number)=>boolean,pots:Planter[]){
  const rand=random(7731);
  const ctx=canvas(96);
  const radial=ctx.createRadialGradient(48,48,0,48,48,47);
  radial.addColorStop(0,"#15120cd9");
  radial.addColorStop(.34,"#1617079d");
  radial.addColorStop(.64,"#1f201645");
  radial.addColorStop(1,"#31230c00");
  ctx.fillStyle=radial;ctx.fillRect(0,0,96,96);
  const shadows=new Batch(new T.PlaneGeometry(),new T.MeshBasicMaterial({
    map:painted(ctx),transparent:true,depthWrite:false,polygonOffset:true,polygonOffsetFactor:-1
  }));
  for(const {x,z} of pots)shadows.add(x,-.008,z,1.54,1.54,1,0xffffff,0,-Math.PI/2);
  const grass=canvas(256,128);
  for(let i=0;i<133;i++){
    const x=rand()*246+5,y=32*rand()+26+Math.abs(x-128)*.46,dx=rand()*41-20;
    grass.fillStyle=["#5f742b","#81943b","#46641f","#738839","#b4ae60"][i%5];
    grass.beginPath();grass.moveTo(x-2,126);grass.quadraticCurveTo(x-4,68,x+dx,y);
    grass.quadraticCurveTo(x+2,72,x+3,126);grass.fill();
    if(i%17===0){
      grass.fillStyle=i%2?"#f8e6af":"#ffc42e";
      grass.beginPath();grass.arc(x+dx,y,3.5,0,Math.PI*2);grass.fill();
    }
  }
  const blades=new Batch(new T.PlaneGeometry(),new T.MeshLambertMaterial({
    map:painted(grass),alphaTest:.36,side:T.DoubleSide
  }));
  const m=new T.Matrix4(),p=new T.Vector3(),q=new T.Quaternion(),s=new T.Vector3();
  const bases=["Trunks · olive and pine","promenade · disc","promenade · post","promenade · pot","promenade · fruit","promenade · leaf"];
  for(const name of bases) {
    const parts=town.getObjectByName(name) as T.InstancedMesh;
    if(!parts)continue;
    for(let i=0;i<parts.count;i++){
      parts.getMatrixAt(i,m);m.decompose(p,q,s);
      const {x,y,z}=p;
      const tree=name.startsWith("Trunks");
      if(y-s.y*.5>.06 || s.x<.06 || s.x>6 || (tree&&s.x<.22))continue;
      const width=tree?3.6:Math.max(.56,s.x*1.8);
      shadows.add(x,-.008,z,width,width,1,0xffffff,0,-Math.PI/2);
      if((tree||s.x>5)&&Math.hypot(x,z)<92) {
        const count=tree?16:82;
        for(let k=0;k<count;k++){
          const a=k*2.4,r=tree ? .31+rand()*1.29:s.x*.5+rand()*.52;
          const u=x+Math.cos(a)*r,v=z+Math.sin(a)*r;
          if(green(u,v))blades.add(u,.052,v,.41+rand()*.38,.16+rand()*.18,1,0xffffff,a);
        }
      }
    }
  }
  shadows.finish(town,"Roots · contact",false,false).renderOrder=2;
  blades.finish(town,"Wild grass",false);
}
