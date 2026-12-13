import { Suspense, useEffect, useMemo, useRef, useState, type RefObject } from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { Html, useGLTF } from "@react-three/drei";
import * as T from "three";
import { piazzaSites } from "./coast/sites";
import { townScene } from "./coast/town";
import { disposeTown } from "./coast/shared";
import { rainMirror, type RainMirror } from "./coast/rain";
import { Water } from "./coast/Water";
import { Launches } from "./coast/Launches";
import { ActorShadows, Footfall, ACTOR_LAYER } from "./coast/Shadows";
import { harborLeadUrl } from "../scene/avatar";
import { Character } from "../scene/Character";
import type { ViewAngles } from "../useGameControls";
import type { HarborMap, Resident, Person, State } from "./types";
import { Vehicles } from "./rides/Vehicles";
import { ActorTrack } from "./motion";
import { cameraWalls } from "./camera";
import { sceneryGuard, spaceResidents, type RenderedResident, type SceneryGuard } from "./spacing";
import { Sky,prepareSky } from "./Sky";
import { prepareArrival } from "../scene/portrait";
import { FirstFrame } from "./FirstFrame";
import { FrameBadge, initialDpr, Resolution } from "./Graphics";
import { parsePreferences, preferenceKey, portraitDistance, profiles, sceneQuality, type Preferences, type Quality, type Reading } from "./quality";
import { partitionTown, DETAIL_LAYER } from "./townDetail";
import { Icon } from "./Icon";
import { Stage } from "./council/Stage";
import type { Shot } from "./council/meeting";

const kitFiles=["/3d/assets/harbor/riviera-kit.glb","/3d/assets/harbor/levante.glb","/3d/assets/harbor/tramontana.glb","/3d/assets/harbor/syringa.glb"];
useGLTF.preload(harborLeadUrl);
useGLTF.preload(kitFiles);
useGLTF.preload("/3d/assets/harbor/gozzo.glb");
prepareSky();
try {
  if(parsePreferences(localStorage.getItem(preferenceKey)).quality!=="smooth")prepareArrival();
} catch { /* Storage may be disabled. Portraits can also load on demand. */ }

interface Props extends Preferences {
  shot?:Shot;
  onReady:()=>void;
  map: HarborMap; state: State; player: ActorTrack; angles: RefObject<ViewAngles>; zoom: RefObject<number>;
}
const HEIGHT: Record<string, number> = { bangboo: 1.03, pompom: 1.18, player: 1.7, zhongli: 1.74 };

function Buildings({map,quality,stamp,mirror,shot}: {map: HarborMap;quality:Quality;stamp:string;mirror:RainMirror;shot?:Shot}) {
  const [kit,props,custom,trees]=useGLTF(kitFiles);
  const {town,update,updateWater,updateClock,updateGarden,followSun}=useMemo(()=>{
    const scene=townScene(map,kit.scene,props.scene,custom.scene,trees.scene,mirror);
    return {...scene,update:partitionTown(scene.town)};
  },[map,kit.scene,props.scene,custom.scene,trees.scene,mirror]);
  useFrame(({camera,clock,gl})=>{
    updateClock(stamp);
    updateGarden(clock.elapsedTime,camera.position.x,camera.position.z,profiles[quality].detail,stamp);
    if(followSun(camera))gl.shadowMap.needsUpdate=true;
    update(camera.position.x,camera.position.z,profiles[quality].detail);
    updateWater(clock.elapsedTime,camera,profiles[quality].detail);
  },-.8);
  const gl = useThree(state=>state.gl);
  const camera=useThree(state=>state.camera);
  useEffect(()=>{
    const enabled=camera.layers.isEnabled(DETAIL_LAYER);
    camera.layers.enable(DETAIL_LAYER);
    return ()=>{if(!enabled)camera.layers.disable(DETAIL_LAYER)};
  },[camera]);
  useEffect(()=>{
    gl.shadowMap.autoUpdate = false;
    gl.shadowMap.needsUpdate = true;
    return ()=>{gl.shadowMap.autoUpdate = true;disposeTown(town)};
  },[gl, town]);
  return <><primitive object={town}/>{shot&&<Stage map={map} town={town} shot={shot}/>}</>;
}

function activity(pose:Person,talking:boolean) {
  const sitting=pose.seat_height || pose.seat_pose;
  if (sitting) return sitting>.53 ? "chair" : "sit";
  return pose.moving ? (pose.running ? "run" : "walk") : talking ? "talk" : "idle";
}

function Actor({id,pose,npc,tick,talking,active,track,lodDistance,zoom,rendered,guard,avatar,portraitRange}: {
  portraitRange:number;
  guard:SceneryGuard;
  avatar?:RefObject<T.Group>;
  rendered?:RenderedResident[];
  zoom?:Props["zoom"];
  lodDistance?:number;
  id:string; pose:Person; npc?:Resident; tick:number; talking:boolean; active:boolean; track?:ActorTrack
}) {
  const own=useRef<T.Group>(null);
  const group=avatar??own;
  const [path]=useState(()=>track??new ActorTrack(pose,tick,performance.now()));
  const speaking=Boolean(npc?.speech);
  const [clip,setClip]=useState(()=>activity(pose,talking||speaking));
  const action=useRef(clip);
  useEffect(()=>{
    if(npc)path.push(pose,tick,performance.now());
  },[pose,tick,path,npc]);
  useFrame(({camera})=>{
    const p=path.sample(performance.now());
    guard(p,p.seat_id);
    if (group.current) {
      group.current.position.set(p.x,0,p.z);
      group.current.rotation.y=p.yaw;
      rendered?.push({position:group.current.position,moving:p.moving,seated:!!p.seat_id});
      const distance=camera.position.distanceToSquared(group.current.position);
      group.current.visible=npc?distance<65*65:talking||(zoom?.current??6)>=1;
    }
    // Switch clips only on a state transition, never on same-tick input acknowledgements.
    const next=activity(p,talking||speaking);
    if(next!==action.current) {
      action.current=next;
      setClip(next);
    }
  },-2);
  const height=HEIGHT[id]??1.55;
  const seated=clip==="sit"||clip==="chair";
  return <group ref={group}>
    <Suspense fallback={null}>
      <Character id={id} centerMotion portraitRange={talking && portraitRange ? Math.max(12,portraitRange) : portraitRange}
        shadowLayer={ACTOR_LAYER} height={height}
        lodDistance={talking && lodDistance!==undefined ? Infinity : lodDistance} color={npc?"#006c64":"#cd7636"} anim={clip}/>
    </Suspense>
    {!seated&&<Footfall height={height}/>}
    {npc&&<Html position={[0,height+(seated ? .1 : .3),0]} center zIndexRange={[25,3]} style={{pointerEvents:"none"}}>
      <div className={"resident-tag"+(active?" active":"")} data-resident={id}>
        {speaking&&!talking&&<span>{npc.speech}</span>}
        <strong>{active&&<Icon name="pin" size={14}/>}{npc.name}</strong>
      </div>
    </Html>}
  </group>;
}

function Camera({player,angles,zoom,map,partner,avatar}: Pick<Props,"player"|"angles"|"zoom"|"map">&{partner?:Resident;avatar:RefObject<T.Group>}) {
  const radius=useRef(zoom.current??6);
  const helm=useRef({id:"",yaw:0,pitch:0});
  // The camera and the walker share the same landmark transforms.
  const walls=useMemo(()=>{
    const {footprint,column}=piazzaSites(map);
    return cameraWalls({...map,buildings:[...map.buildings,
      {id:"agency",footprint,h:4.4,color:""},
      {id:"fountain",footprint:column,h:2.3,color:""}]});
  },[map]);
  const [shot]=useState(()=>({
    partner:"",bearing:0,position:new T.Vector3(),aim:new T.Vector3(),
    rotation:new T.Quaternion(),orientation:new T.Euler(),matrix:new T.Matrix4(),
    blend:0,lower:0
  }));
  useFrame(({camera,size},dt)=>{
    const p=player.pose;
    const view=angles.current!,drive=helm.current;
    if((p.vehicle??"")!==drive.id) {
      if(p.vehicle) {
        drive.pitch=view.pitch;
        view.yaw=0;view.pitch=.32;
      }else{
        view.pitch=drive.pitch;view.yaw=drive.yaw;
      }
      drive.id=p.vehicle??"";
      shot.blend=.26;
    }
    const yaw=p.vehicle?Math.PI-p.yaw+view.yaw:view.yaw;
    const pitch=p.vehicle?Math.max(.025,view.pitch):view.pitch;
    drive.yaw=yaw;
    const delta=Math.min(.08,dt);
    const other=partner?.id??"";
    const changed=other!==shot.partner;
    if(changed) {
      shot.partner=other;
      shot.blend=.27;
    }
    if(camera instanceof T.PerspectiveCamera && partner) {
      const {width:w,height:h}=size;
      const wide=w>950, mx=(p.x+partner.x)/2, mz=(p.z+partner.z)/2;
      const dx=partner.x-p.x,dz=partner.z-p.z;
      const d=Math.hypot(dx,dz);
      const ox=wide?Math.min(w*.22,300):0, oy=wide?0:h*.26;
      if (!camera.view?.enabled||camera.view.offsetX!==ox||camera.view.offsetY!==oy||
          camera.view.width!==w||camera.view.height!==h)camera.setViewOffset(w,h,ox,oy,w,h);
      const r=Math.max(wide?3.55:5.6,(d+1.7)*h/(w-2*ox)/.9);
      // Choose a stable conversation angle once. Re-evaluating ties every frame
      // while the player comes to a halt can flip the shot to the opposite wall.
      if(changed) {
        const bearing=d>.2?Math.atan2(dz,dx):yaw;
        let best=-1;
        for(const a of [bearing+.37,bearing+Math.PI-.37,bearing+.86,bearing+Math.PI-.86]){
          const visible=walls(mx,mz,-Math.sin(a),Math.cos(a),r,.16);
          if(visible>best){best=visible;shot.bearing=a}
          if(best>=r-.01)break;
        }
      }
      const ax=-Math.sin(shot.bearing),az=Math.cos(shot.bearing);
      const actual=Math.max(1.5,walls(mx,mz,ax,az,r,.16));
      shot.position.set(mx+actual*ax,1.25+.16*actual,mz+actual*az);
      shot.aim.set(mx,1,mz);
      shot.rotation.setFromRotationMatrix(shot.matrix.lookAt(shot.position,shot.aim,camera.up));
    } else {
      if(camera instanceof T.PerspectiveCamera && camera.view?.enabled)camera.clearViewOffset();
      const desired=p.vehicle?Math.max(3.6,zoom.current??6):zoom.current??6;
      const ux=-Math.sin(yaw),uz=Math.cos(yaw),cos=Math.cos(pitch);
      // No minimum boom through a wall. Retract immediately, ease back out,
      // and use the existing eye view while the camera is inside the avatar.
      shot.lower=T.MathUtils.damp(shot.lower,p.vehicle||p.seat_height ? .19 : 0,10,delta);
      const clear=walls(p.x,p.z,ux,uz,desired*cos,Math.tan(pitch),1.07-shot.lower)/cos;
      const target=Math.min(clear,pitch<0?(.94-shot.lower)/-Math.sin(pitch):desired);
      radius.current=Math.min(target,T.MathUtils.damp(radius.current,target,7,delta));
      const follow=desired<1 ? 0 : T.MathUtils.smoothstep(radius.current,.52,1.42);
      const boom=radius.current*follow;
      if(avatar.current)avatar.current.visible=boom>=1.05;
      const y=T.MathUtils.lerp(1.65,1.07,follow)+boom*Math.sin(pitch)-shot.lower;
      shot.position.set(p.x+boom*ux*cos,y,p.z+boom*uz*cos);
      shot.rotation.setFromEuler(shot.orientation.set(-pitch,-yaw,0,"YXZ"));
    }
    shot.blend=Math.max(0,shot.blend-delta);
    const alpha=shot.blend>0 ? 1-Math.exp(-19*delta) : 1;
    camera.position.lerp(shot.position,alpha);
    camera.quaternion.slerp(shot.rotation,alpha);
  },-1);
  return null;
}

function Trail({state}:{state:State}) {
  const mesh=useRef<T.InstancedMesh>(null);
  useEffect(()=>{
    const m=mesh.current;
    if(!m)return;
    const pos=new T.Matrix4();
    const points=state.route.slice(0,60);
    points.forEach(([x,z],i)=>m.setMatrixAt(i,pos.makeTranslation(x,.04,z)));
    m.count=points.length;
    m.instanceMatrix.needsUpdate=true;
    m.computeBoundingSphere();
  },[state.route]);
  return <instancedMesh ref={mesh} args={[undefined,undefined,60]}>
    <cylinderGeometry args={[.18,.18,.025,16]}/><meshBasicMaterial color="#ed632f"/>
  </instancedMesh>;
}

function World(props:Props & {requested:Quality}){
  const {map,state,player}=props;
  const avatar=useRef<T.Group>(null);
  const rendered=useMemo<RenderedResident[]>(()=>[],[]);
  const mirror=useMemo(rainMirror,[]);
  const guard=useMemo(()=>sceneryGuard(map),[map]);
  const portraitRange=portraitDistance(props.requested,props.quality);
  const vehicles=state.ride ? [...(state.parked ?? []), state.ride] : state.parked ?? [];
  useFrame(()=>{
    spaceResidents(map,player.pose,rendered,guard);
    rendered.length=0;
  },-1.5); // After all Actor samples (-2), before camera and labels (-1 and later).
  return <>
    <fogExp2 attach="fog" args={["#b7cbd5",.00334]}/>
    <FirstFrame rain={mirror} onReady={props.onReady}/>
    <Sky/>
    <Buildings mirror={mirror} map={map} quality={props.quality} stamp={state.clock} shot={props.shot}/>
    <Water rain={mirror} map={map} low={props.quality!=="high"}/>
    <Suspense fallback={null}><Launches detail={profiles[props.quality].detail}/></Suspense>
    {!props.shot&&<>
    {!(state.ride?.active&&state.ride.mode==="boat")&&<ActorShadows player={player} low={props.quality!=="high"}/>}
    {vehicles.map(vehicle=><Vehicles key={vehicle.mode} vehicle={vehicle} player={player} range={portraitRange}/>)}
    {!state.ride?.active&&<Actor id="player" portraitRange={portraitRange} avatar={avatar} guard={guard} pose={state.player} tick={state.tick} active={false}
      talking={!!state.chat} track={player} zoom={props.zoom}/>}
    {state.people.filter(p=>!(state.ride?.active&&state.ride.guest===p.id)&&Math.hypot(p.x-state.player.x,p.z-state.player.z)<50).map(p=>
      <Actor key={p.id} portraitRange={portraitRange} guard={guard} rendered={rendered} pose={p} npc={p} id={p.id} tick={state.tick} talking={p.id===state.chat}
        lodDistance={profiles[props.quality].animation} active={p.id===state.quest.npc}/> )}
    <Trail state={state}/>
    <Camera player={player} avatar={avatar} map={map} angles={props.angles} zoom={props.zoom}
      partner={state.people.find(person=>person.id===state.chat)}/>
    </>}
  </>;
}

const CAMERA={fov:50,near:.07,far:835};
const GL={antialias:true,powerPreference:"high-performance" as const};
export function Scene(props:Props) {
  const [dpr,setDpr]=useState(()=>initialDpr(props.quality));
  const [sample,report]=useState<Reading|null>(null);
  useEffect(()=>{report(null)},[props.quality,props.monitor]);
  return <><Canvas shadows dpr={dpr} gl={GL} camera={CAMERA}>
    <Resolution quality={props.quality} adjust={setDpr} report={props.monitor?report:undefined}/>
    <World {...props} requested={props.quality} quality={sceneQuality(props.quality,dpr,initialDpr(props.quality))}/>
  </Canvas>
  {props.monitor&&<FrameBadge sample={sample}/>}</>;
}
