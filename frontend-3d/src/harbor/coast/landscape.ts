import * as T from "three";
import { streetTrees } from "./syringa";
import { piazzaSites } from "./sites";
import { ridgeEnvelope } from "./hillEnvelope";
import { boughs, grove } from "./canopy";
import type { HarborMap } from "../types";
import { Batch, canvas, painted, random, surface } from "./shared";

const tau=Math.PI*2;

// Paint a spray of small leaves onto a transparent branch, then arrange sprays
// in a crown. The same atlas is used at reduced density on the distant slopes.
export function leaves() {
  const rand=random(499),ctx=canvas(256);
  for(let i=0;i<87;i++){
    const a=rand()*tau, r=rand()**.54*97, x=128+Math.cos(a)*r, y=128+Math.sin(a)*r;
    const intensity=150+68*rand()+(126-y)*.47;
    ctx.strokeStyle="#705b33";ctx.lineWidth=1.2;
    ctx.beginPath();ctx.moveTo(128,141);ctx.lineTo(x,y);ctx.stroke();
    for(let j=0;j<36;j++){
      const b=rand()*tau, s=29*rand(),c=intensity+(rand()-.64)*52;
      ctx.fillStyle=`rgb(${c},${c},${c*.95})`;
      ctx.beginPath();ctx.ellipse(x+s*Math.sin(b),y+s*Math.cos(b),3+rand()*6,2+rand()*2.5,b,0,tau);
      ctx.fill();
    }
  }
  const material=new T.MeshLambertMaterial({map:painted(ctx),side:T.DoubleSide,alphaTest:.47,emissive:0x102015,emissiveIntensity:.32});
  // Give the cards rounded normals so they read as a continuous canopy in sunlight.
  const spray=new T.PlaneGeometry(1,1,3,3),normal=spray.attributes.normal;
  for(let i=0;i<normal.count;i++){
    const v=new T.Vector3(spray.attributes.position.getX(i),.52+spray.attributes.position.getY(i),.34).normalize();
    normal.setXYZ(i,v.x,v.y,v.z);
  }
  return new Batch(spray,material);
}

function hills(parent:T.Group,forest:Batch,rand:()=>number,map:HarborMap) {
  const edge=ridgeEnvelope(map);
  const vertex:number[]=[],color:number[]=[],uv:number[]=[],index:number[]=[];
  const paint=new T.Color();
  const count=300, depth=52;
  const houses=new Batch(new T.BoxGeometry(),new T.MeshLambertMaterial());
  const cypress=[0x334727,0x283e28,0x405732],pine=[0x627430,0x435a27,0x526330,0x374d27,0x688235];
  for(let i=0;i<=count;i++){
    const a=tau*i/count,dx=Math.cos(a),dz=Math.sin(a);
    const inlet=Math.min(Math.abs(a-.29),Math.abs(a-tau-.29));
    const coast=T.MathUtils.smoothstep(inlet,.21,.64);
    const inner=185-42*Math.pow(dz,2)+40*Math.abs(dx)+21*Math.sin(3*a+1.1);
    const offset=Math.max(0,edge(dx,dz)-inner);
    for(let j=0;j<=depth;j++){
      const d=j/depth;
      const radius=inner+345*d;
      const jitter=i===0||i===count?0:1;
      // Keep the original noise coordinates, preserving the same seed
      // sequence for the houses, garden and street trees.
      const u=dx*radius+jitter*(rand()-.5)*3,v=dz*radius+jitter*(rand()-.5)*3;
      const x=u+dx*offset,z=v+dz*offset;
      const ridges=28*Math.sin(6*a+d*4)+16*Math.sin(12*a-4*d)+15*Math.sin(6*d+a*3)+7*Math.sin(31*a+6*d);
      const rough=3*Math.sin(u*.093)*Math.cos(v*.151)+jitter*rand()*2;
      const y=-9+coast*(Math.min(1,d*4.1)*(37+ridges*.44+rough)+d*60+10*Math.sin(d*14+a*5));
      vertex.push(x,y,z);uv.push((x+z)/65,(x-z+y*.72)/65);
      const t=.62+.17*Math.sin(9*a+11*d)+.24*rand();
      paint.setRGB(t*.36,t*.56,t*.37).toArray(color,color.length);
      if(i&&j) {
        const u=vertex.length/3-1;
        index.push(u,u-1,u-depth-1,u-1,u-depth-2,u-depth-1);
      }
      if(y<1 || j>43)continue;
      if(j<19 && y>15 && rand()<.01){
        const h=3.2+rand()*3;
        houses.add(x,y,z,11,h*2,8,[0xe69f6d,0xeed6ad,0xf4da9d][i%3],a);
        houses.add(x,y+h,z,12,1.25,9,0xa04e32,a);
        for(const side of [-1,1])for(let col=-2;col<=2;col++){
          houses.add(x+col*1.7*Math.cos(a)+side*Math.sin(a)*4.1,y+h-1.75,
            z-col*1.7*Math.sin(a)+side*Math.cos(a)*4.1,.95,1.73,.25,0x283831,a);
          if(Math.abs(col)<2)houses.add(x+col*1.7*Math.sin(a)+side*Math.cos(a)*5.51,y+h-1.75,
            z+col*1.7*Math.cos(a)-side*Math.sin(a)*5.51,.25,1.73,.95,0x303830,a);
        }
      }else{
        const slim=rand()<.085, h=6+rand()*11, w=slim?3:11+rand()*9;
        const tone=slim?cypress[i%3]:pine[Math.floor(rand()*pine.length)];
        forest.add(x+rand()*5-2.5,y+rand()*3,z+rand()*5-2.5,w,h,1,tone,1.5*Math.PI-a,0,(rand()-.5)*.21);
      }
    }
  }
  const g=new T.BufferGeometry();
  g.setAttribute("position",new T.Float32BufferAttribute(vertex,3));
  g.setAttribute("uv",new T.Float32BufferAttribute(uv,2));
  g.setAttribute("color",new T.Float32BufferAttribute(color,3));
  g.setIndex(index);g.computeVertexNormals();
  const ridge=new T.Mesh(g,new T.MeshLambertMaterial({vertexColors:true,side:T.DoubleSide,map:surface("aerial_grass_rock")}));
  ridge.name="Monte · ridgeline";
  parent.add(ridge);
  houses.finish(parent,"Villas",false,false);
}

export function landscape(parent:T.Group,map:HarborMap,green:(x:number,z:number)=>boolean,
    free:(x:number,z:number)=>boolean,walkable:(x:number,z:number)=>boolean,
    asset:T.Object3D,shadeTree:(x:number,z:number,width:number)=>void) {
  const rand=random(518);
  const time={value:0};
  const models=streetTrees(parent,asset,time),{office,pool}=piazzaSites(map);
  const forest=leaves(),near=boughs(time),trees=grove();
  const wood=new Batch(new T.CylinderGeometry(.31,.54,1,7),new T.MeshLambertMaterial({map:surface("rough_plaster_03")}));
  hills(parent,forest,rand,map);
  const tones=[0x657f3c,0x59784a,0x496b32,0x76884c,0x496430];
  const occupied: [number,number][]=[];
  const land=new T.Shape(map.shore.concat([[145,-250],[-250,-250],[-250,255],[256,255]]).map(([x,z])=>new T.Vector2(x,z)));
  const ctx=canvas(1);
  ctx.beginPath();
  for(const p of land.getPoints())ctx.lineTo(p.x,p.y);
  const inStreet=(x:number,z:number)=>{
    for(let i=-2;i<=2;i++)for(let j=-2;j<=2;j++)if(walkable(x+i,z+j))return true;
    return false;
  };
  for(let i=0;i<6100;i++){
    const x=rand()*414-225,z=rand()*328-156;
    if(!green(x,z)||!ctx.isPointInPath(x,z)||inStreet(x,z)||!free(x,z))continue;
    if(occupied.some(([a,b])=>(x-a)**2+(z-b)**2<24))continue;
    occupied.push([x,z]);
    const slim=rand()<.24,w=slim?1.55:4.3+rand()*2.7,h=slim?8+rand()*5:5+rand()*4;
    const crown=slim?h*.84:h*.46;
    const nearTown=Object.values(map.landmarks).some(p=>(x-p.x)**2+(z-p.z)**2<52**2);
    const count=nearTown?17:5;
    const canopy=nearTown?near:forest;
    const y=h-crown*.5;
    const base=slim?0x315536:tones[i%5];
    const rotation=rand()*tau;
    const individual=nearTown&&!slim&&(Math.hypot(x-office.x,z-office.z)<31||Math.hypot(x-pool.x,z-pool.z)<26);
    if(nearTown&&!slim)shadeTree(x,z,w);
    if(individual)models.place(x,z,h,w,rotation);
    const fork=nearTown&&!slim&&!individual?trees.trunk(x,z,y,.072*h):null;
    if(!fork&&!individual)wood.add(x,y*.47,z,.068*h,y,.063*h,0xa29784,rotation,0,.035);
    for(let j=0;j<count;j++){
      const a=j*2.4;
      const r=Math.sqrt(rand())*(fork ? .422 : .37)*w;
      const dx=r*Math.cos(a),dz=r*Math.sin(a);
      const lift=rand()*.52-.33+.22*(1-r/w);
      const col=new T.Color(base).multiplyScalar(.59+rand()*.57+lift*.78);
      const width=w*(.54+.28*rand()),height=crown*(.58+rand()*.34);
      const pitch=slim?0:-.22+rand()*.85,roll=slim?0:rand()*.47-.23;
      // Keep consuming the seeded samples, so other trees stay in place.
      if(individual)continue;
      if(nearTown){
        const size=slim?1.05:.597+.134*Math.sin(3.7*j+rotation);
        col.lerp(new T.Color(slim?0x4f724b:0x74845a),.35);
        if(!slim&&lift>.12)col.lerp(new T.Color(0xada050),lift*.43);
        canopy.add(x+dx,y+crown*lift,z+dz,width*size,height*(slim?.9:.849),width*size,col,a,pitch,roll);
      }else canopy.add(x+dx,y+crown*lift,z+dz,width,height,1,col,a,pitch,roll);
      if(fork){
        if(j<5||r>w*.355)trees.fork(fork,x+dx,y+crown*lift,z+dz,j<5?.173:.087);
        if(j<7){
          const tip=new T.Color(0x73885b).lerp(col,.3).multiplyScalar(.7+lift*.23);
          near.add(x+dx*.881+.22,y+crown*lift-.677,z+dz*.92-.138,
            width*.339,height*.41,width*.359,tip,rotation-a,-pitch*.86,roll*.38);
        }
        continue;
      }
      if(j>=5||slim)continue;
      const start=y*.55, dy=y+crown*lift-start;
      wood.add(x+dx*.52,start+dy*.5,z+dz*.52,.18,Math.hypot(dy,r),.18,0x8c816e,
        Math.atan2(dx,dz),Math.atan2(r,dy));
    }
  }
  trees.finish(parent);
  near.finish(parent,"Pines · street");
  forest.finish(parent,"Maquis · hills",false,false);
  wood.finish(parent,"Trunks · olive and pine");
  const update=models.finish();
  update(office.x,office.z,1);
  return (seconds:number,x:number,z:number,detail:number)=>{time.value=seconds;update(x,z,detail)};
}
