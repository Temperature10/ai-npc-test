import { useMemo, useEffect } from "react";
import * as T from "three";
import { Batch, canvas, painted, disposeTown, SEA_LEVEL } from "../coast/shared";
import type { Ride } from "../types";

function sign(group:T.Group,label:string,width:number,x:number,y:number,z:number,yaw:number,red=false){
  const c=canvas(640,144);
  c.fillStyle=red?"#803b2b":"#0e4849";c.fillRect(0,0,640,144);
  c.strokeStyle="#f4c484";c.lineWidth=4;c.strokeRect(8,8,624,128);
  c.fillStyle="#fff6d4";c.textAlign="center";c.textBaseline="middle";
  c.font='bold 68px "Microsoft YaHei"';c.fillText(label,320,72,572);
  const m=new T.Mesh(new T.PlaneGeometry(width,width*.225),new T.MeshStandardMaterial({
    map:painted(c),roughness:.68,side:T.DoubleSide,emissive:0x111111}));
  m.position.set(x,y,z);m.rotation.y=yaw;group.add(m);
}

function yard(gates:NonNullable<Ride["gates"]>){
  const root=new T.Group(),boxes=new Batch(new T.BoxGeometry(),new T.MeshStandardMaterial({roughness:.72}));
  const sand=0xf2dbb0,iron=0x244446,wood=0x97522e,ochre=0xe79833;
  for(const [isRamp,anchor] of [[true,gates.ramp],[false,gates.steps]] as const){
    const [x,z,yaw]=anchor;
    const block=(u:number,y:number,v:number,w:number,h:number,d:number,color:number,tilt=0)=>{
      boxes.add(x+Math.cos(yaw)*u+Math.sin(yaw)*v,y,z-Math.sin(yaw)*u+Math.cos(yaw)*v,w,h,d,color,yaw,tilt);
    };
    block(0,1.52,.12,2.94,3.04,.24,iron);
    if(isRamp){
      for(let i=0;i<16;i++)block(0,.43+i*.136,.27,2.64,.122,.085,i%2?0x77675c:0x867769);
      block(0,.12,.85,2.87,.16,1.48,0xb6a58c,.17);
      for(const s of [-1,1]){
        block(1.32*s,.23,.85,.105,.079,1.46,ochre,.17);
        block(.85*s,.54,.82,.74,.66,.69,wood);
        for(const j of [-1,1])block(.85*s+.21*j,.56,.82,.063,.683,.716,0x4f493c);
      }
    }else{
      for(const s of [-1,1]){
        block(.65*s,1.48,.28,1.22,2.12,.12,wood);
        block(.65*s,1.74,.35,.98,1.36,.05,0x375458);
        block(.15*s,1.31,.405,.04,.37,.064,ochre);
      }
      for(let j=0;j<3;j++)block(0,.082+j*.155,.88-j*.185,3.1,.153,1.3-j*.37,j%2?sand:0xd4b994);
    }
    block(0,2.86,.45,3.14,.68,.18,iron);
    sign(root,isRamp?"科研工坊 · 卸货":"游客正门 · 禁卸",3.02,x+.55*Math.sin(yaw),2.86,z+.55*Math.cos(yaw),yaw,!isRamp);
  }
  const [x,z]=gates.island;
  for(let i=0;i<10;i++)boxes.add(x,.095,z+i*.46-2.07,1.14,.19,.455,i%2?sand:0x345659);
  for(const s of [-1,1]){
    boxes.add(x,.97,z+1.83*s,.09,1.85,.09,iron);
    boxes.add(x,1.87,z+1.83*s,.23,.19,.23,ochre);
  }
  for(const [i,name] of ["←　游客正门","卸货区　→"].entries()){
    boxes.add(x,1.72-.47*i,z-1.83,1.93,.436,.091,iron);
    sign(root,name,1.89,x,1.72-.47*i,z-1.881,Math.PI,!i);
  }
  boxes.finish(root,"Workshop · trial gates",false);
  return root;
}

function markings(key:string,sea:boolean){
  const path=JSON.parse(key) as number[][];
  const group=new T.Group();
  // Narrow in-world chevrons. Break at each bend rather than cutting across walls.
  const lines=new Batch(new T.BoxGeometry(),new T.MeshBasicMaterial({
    color:0xffffff,transparent:true,opacity:sea?.48:.74,depthWrite:false}));
  const y=sea?SEA_LEVEL+.026:.046;
  for(let i=1;i<path.length;i++){
    const [x,z]=path[i-1],[a,b]=path[i],ang=Math.atan2(a-x,b-z),len=Math.hypot(a-x,b-z);
    const count=Math.max(1,Math.round(len/(sea?8:5.5)));
    for(let j=0;j<count;j++){
      const t=(j+.5)/count;
      for(const s of [-1,1])lines.add(x+(a-x)*t+.187*s*Math.cos(ang),y,
        z+(b-z)*t-.187*s*Math.sin(ang),.11,.012,.51,0xffca74,ang-s*.95);
    }
  }
  const [gx,gz]=path[path.length-1];
  for(const s of [-1,1]){
    lines.add(gx+s*1.33,y,gz,.112,.012,3,0xffca74);
    lines.add(gx,y,gz+s*1.5,2.77,.012,.112,0xffca74);
  }
  lines.finish(group,"Harbor · optional route",false,false).renderOrder=6;
  return group;
}

export function Gangplank({link}:{link:number[][]}){
  const [x,z]=link[link.length-1],[a,b]=link[link.length-2];
  const angle=Math.atan2(x-a,z-b);
  return <group position={[x,-.038,z]} rotation-y={angle}>
    {Array.from({length:11},(_,i)=><mesh key={i} position={[0,0,.21-.184*i]} receiveShadow>
      <boxGeometry args={[1.05,.085,.176]}/>
      <meshStandardMaterial color={i%2?"#b27549":"#bc8254"} roughness={.72}/>
    </mesh>)}
    {[-1,1].map(s=><mesh key={s} position={[s*.49,.027,-.71]} receiveShadow>
      <boxGeometry args={[.068,.095,2.04]}/><meshStandardMaterial color="#744126"/>
    </mesh>)}
  </group>;
}

export function Course({ride}:{ride:Ride}){
  const sea=ride.mode==="boat",path=JSON.stringify(ride.path);
  const gates=ride.gates;
  const props=useMemo(()=>gates?yard(gates):null,[ride.id,!!gates]);
  const hints=useMemo(()=>markings(path,sea),[path,sea]);
  useEffect(()=>()=>{if(props)disposeTown(props)},[props]);
  useEffect(()=>()=>disposeTown(hints),[hints]);
  return <>{props&&<primitive object={props}/>}<primitive object={hints}/></>;
}
