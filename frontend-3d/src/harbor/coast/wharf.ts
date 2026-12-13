import * as T from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import { Batch,canvas,painted,random } from "./shared";

type Spot={x:number;z:number;yaw:number};

// One two-sided turned cloth. The centre stays flat against the plates;
// the hem falls over the table edge and is shorter next to the chairs.
function tablecloth(){
  const n=88,points:number[]=[],uv:number[]=[],indices:number[]=[];
  for(let i=0;i<=n;i++){
    const theta=i*2*Math.PI/n,x=Math.cos(theta),z=Math.sin(theta);
    const flutes=.57*Math.sin(theta*17)+.32*Math.sin(theta*26+.6)+.31*Math.cos(theta*37);
    const drop=.148+.075*z*z+.019*Math.sin(theta*9+.48)+.024*flutes;
    for(const [r,y,f] of [[.0364,0,0],[.634,0,0],[.66,-.004,0],[.679,-.02,.085],[.682,-.04,.22],
      [.696,0,.54],[.718,0,.85],[.724,0,.93],[.726,0,1]]){
      const size=r+.023*flutes*f;
      points.push(size*x,y-drop*f,size*z);
      uv.push(.5+x*(r+.144*f)/1.8,.5-z*(r+.144*f)/1.8);
      const a=points.length/3-1;
      if(i&&f+r>.04)indices.push(a-10,a-1,a,a-10,a,a-9);
    }
  }
  const geo=new T.BufferGeometry();
  geo.setAttribute("position",new T.Float32BufferAttribute(points,3));
  geo.setAttribute("uv",new T.Float32BufferAttribute(uv,2));
  geo.setIndex(indices);geo.computeVertexNormals();
  return geo;
}

function clothMap(served:boolean){
  const ctx=canvas(768),rng=random(472);
  ctx.fillStyle="#efdbc0";ctx.fillRect(0,0,768,768);
  const s=768/1.8;
  ctx.translate(384,384);ctx.scale(s,s);
  for(const r of [.57,.582,.626,.742,.799,.834,.852]){
    ctx.lineWidth=r===.799?.037:.004;
    ctx.strokeStyle=r===.626?"#b59261":"#2f6a65";
    ctx.beginPath();ctx.arc(0,0,r,0,2*Math.PI);ctx.stroke();
  }
  ctx.globalCompositeOperation="multiply";
  for(let i=0;i<768;i++){
    ctx.fillStyle=i%2?"#8664440d":"#b29b860b";
    ctx.fillRect((i-384)/s,-.9,.00165,1.8);ctx.fillRect(-.9,(i-384)/s,1.8,.00165);
  }
  for(let i=0;i<39000;i++) {
    ctx.fillStyle=i%2?"#4b292117":"#836b4711";
    ctx.fillRect(1.8*rng()-.9,1.8*rng()-.9,.003,.004);
  }
  const shadow=(x:number,z:number,r:number)=>{
    const c=ctx.createRadialGradient(x,z,0,x,z,r);
    c.addColorStop(0,"#211b17bd");c.addColorStop(.51,"#352b2194");c.addColorStop(1,"#60483000");
    ctx.fillStyle=c;ctx.fillRect(x-r,z-r,r*2,r*2);
  };
  shadow(0,0,.097);
  if(served){
    shadow(0,-.332,.112);shadow(-.063,.331,.217);shadow(.23,.228,.133);
    for(const sign of [-1,1])shadow(.412*sign,.092*sign,.168);
  }
  return painted(ctx);
}

export function cafeLinen(parent:T.Group,tables:Spot[]){
  const g=tablecloth();
  for(const served of [true,false]){
    const mat=new T.MeshStandardMaterial({map:clothMap(served),side:T.DoubleSide,roughness:.94});
    const cloth=new Batch(g,mat);
    tables.forEach(({x,z,yaw},i)=>{
      if((i!==1)===served)cloth.add(x,.833,z,1,1,1,0xffffff,yaw);
    });
    cloth.finish(parent,"Caffè · linen",false);
  }
}

// Follow the existing lantern brackets. Mould the pale straps onto the tube,
// and drape a continuous hand line between their four pairs of knots.
export function lifebuoys(parent:T.Group,rings:Spot[]){
  const parts:T.BufferGeometry[]=[];
  function add(geo:T.BufferGeometry,tint:number){
    const p=geo.getAttribute("position"),c=new T.Color(tint),col:number[]=[];
    for(let i=0;i<p.count;i++){
      const f=.92+.066*Math.cos(p.getY(i)*121+p.getX(i)*86);
      col.push(f*c.r,f*c.g,f*c.b);
    }
    geo.setAttribute("color",new T.Float32BufferAttribute(col,3));parts.push(geo);
  }
  add(new T.TorusGeometry(.391,.084,14,64),0xcd4326);
  const rope:T.Vector3[]=[];
  for(let j=0;j<4;j++){
    const a=j*Math.PI/2;
    for(const [angle,arc,r,tint] of [[-.213,.426,.086,0xeedbb6],[-.225,.02,.087,0x885443],[.205,.02,.087,0x885443]])
      add(new T.TorusGeometry(.391,r,14,8,arc).rotateZ(a+angle),tint);
    for(let i=0;i<14;i++){
      const t=i/14,b=a+t*Math.PI/2,d=.473+.101*Math.sin(t*Math.PI);
      rope.push(new T.Vector3(d*Math.cos(b),d*Math.sin(b)-.06*Math.sin(Math.PI*t),.024));
    }
    add(new T.TorusGeometry(.088,.009,6,16).rotateX(Math.PI/2).translate(.391,0,0).rotateZ(a),0x945b32);
  }
  add(new T.TubeGeometry(new T.CatmullRomCurve3(rope,true),96,.011,6,true),0xe0c291);
  const g=mergeGeometries(parts);
  for(const p of parts)p.dispose();
  const paint=new Batch(g,new T.MeshStandardMaterial({vertexColors:true,roughness:.66}));
  for(const {x,z,yaw} of rings)paint.add(x,1.27,z,1,1,1,0xffffff,yaw);
  paint.finish(parent,"Porto · lifebuoys");
}
