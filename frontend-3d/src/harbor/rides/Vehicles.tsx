import { Suspense, useEffect, useMemo, useRef } from "react";
import { useFrame } from "@react-three/fiber";
import * as T from "three";
import { Character } from "../../scene/Character";
import { ACTOR_LAYER, Footfall } from "../coast/Shadows";
import { SEA_LEVEL } from "../coast/shared";
import type { ActorTrack } from "../motion";
import type { Pair, ParkedVehicle, Ride } from "../types";
import { dinghy, kart, disposeVehicle } from "./models";
import { pilotPose } from "./pose";
import { Course, Gangplank } from "./Course";
import { Wake } from "./Wake";

type Model=ReturnType<typeof kart>|ReturnType<typeof dinghy>;
function Rider({id,row,model,range}:{id:string;row:number;model:Model;range:number}){
  const body=useRef<T.Group>(null);
  const boat="oars" in model;
  const solve=useRef<ReturnType<typeof pilotPose>>();
  const height=id==="bangboo"?.88:id==="pompom"?1.18:id==="player"?1.7:id==="zhongli"?1.74:1.55;
  const grip=(s:number,target:T.Vector3)=>{
    if("oars" in model){
      const blade=model.oars[row*2+(s===1?1:0)];
      blade.pivot.localToWorld(target.set(-s*.341,.013,0));
    }else if(row){
      const t=s<0?model.brace:0;
      model.root.localToWorld(target.set(-.338+s*.163-.095*t,.592+.19*t,.208-.804*t));
    }else{
      model.steering.localToWorld(target.set(s*.163,.04,-.045));
    }
  };
  useFrame(()=>{
    if(!body.current)return;
    solve.current??=pilotPose(body.current,boat,row,id==="pompom");
    solve.current?.(grip);
  },.15);
  return <group ref={body} position={boat?[0,id==="bangboo"?.385:-.14,row?.62:-.68]:[row?-.338:.338,id==="bangboo"?.36:-.158,-.18]}>
    <Character id={id} centerMotion height={height} shadowLayer={ACTOR_LAYER}
      portraitRange={range} color={row?"#006c64":"#cd7636"} anim={id==="bangboo"?"idle":"chair"}/>
  </group>;
}

function station(vehicle: Ride | ParkedVehicle): [Pair, number] {
  if (!("path" in vehicle)) return vehicle.mooring;
  if (vehicle.mooring) return vehicle.mooring;
  const [[x,z],[a,b]]=vehicle.path;
  return [[x,z],Math.atan2(a-x,b-z)];
}

export function Vehicles({vehicle,player,range}:{vehicle:Ride|ParkedVehicle;player:ActorTrack;range:number}){
  const boat=vehicle.mode==="boat";
  const ride="id" in vehicle ? vehicle : undefined;
  const [[x,z],parkedYaw]=station(vehicle);
  const model=useMemo(()=>boat?dinghy():kart(),[boat]);
  const holder=useRef<T.Group>(null);
  const sway=useRef({phase:0,power:0,turn:0});
  useEffect(()=>()=>disposeVehicle(model.root),[model]);
  useFrame(({clock},dt)=>{
    const g=holder.current;
    if(!g)return;
    const p=ride?.active?player.sample(performance.now()):player.pose;
    const t=clock.elapsedTime;
    const speed=ride?.active?p.speed??0:0;
    g.visible=ride?.active||Math.hypot(x-p.x,z-p.z)<45;
    g.position.set(ride?.active?p.x:x,boat?SEA_LEVEL+Math.sin(t*2.16)*.021:0,ride?.active?p.z:z);
    const yaw=ride?.active?p.yaw:parkedYaw;
    g.rotation.set(boat?Math.sin(1.7*t)*.017:0,yaw,boat?Math.cos(t*1.72)*.023:0,"YXZ");
    const v=sway.current;
    const damp=(from:number,to:number)=>T.MathUtils.damp(from,to,16,Math.min(.075,dt));
    v.turn=damp(v.turn,ride?.active?p.steer??0:0);
    if("oars" in model){
      v.phase=damp(v.phase,ride?.active?p.stroke??0:0);
      v.power=damp(v.power,ride?.active?p.rowing??0:0);
      for(const {pivot,s,row} of model.oars){
        pivot.visible=!row||!!ride?.guest;
        const phase=v.phase*Math.PI*2-row*.11;
        const press=Math.sin(phase)*Math.abs(v.power);
        pivot.rotation.y=s*(-.49*Math.cos(phase)*v.power+v.turn*.096);
        pivot.rotation.z=-s*(.262+.287*press);
        pivot.rotation.x=.94*(1-Math.max(0,press));
      }
    }else{
      model.brace=damp(model.brace,speed<-.15?1:0);
      model.lamps.emissiveIntensity=ride?.active&&p.brake?4.2:.3;
      model.steering.rotation.z=v.turn*.74;
      for(const {turn,spin,front} of model.wheels){
        turn.rotation.y=front?-v.turn*.42:0;
        spin.rotation.x+=speed*Math.min(.08,dt)/.23;
      }
    }
  },-2);
  return <>
    {ride?.active&&<Course ride={ride}/>}
    {vehicle.dock_link&&<Gangplank link={vehicle.dock_link}/>}
    <group ref={holder}>
      <primitive object={model.root}/>
      {!boat&&<Footfall height={2.5}/>}
      {ride?.active&&<Suspense fallback={null}>
        <Rider id="player" row={0} model={model} range={range}/>
        {ride.guest&&<Rider id={ride.guest} row={1} model={model} range={range}/>}
      </Suspense>}
    </group>
    {ride?.active&&"oars" in model&&<Wake rig={model.root} player={player} oars={model.oars}/>}
  </>;
}
