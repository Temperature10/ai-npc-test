import { Suspense, useEffect, useLayoutEffect, useMemo } from "react";
import { useFrame, useThree } from "@react-three/fiber";
import * as T from "three";
import { Character } from "../../scene/Character";
import { ACTOR_LAYER, ActorShadows } from "../coast/Shadows";
import type { HarborMap } from "../types";
import { roster, type Shot } from "./meeting";

type Seat={id:string;x:number;z:number;yaw:number;height:number};

// The master bistro table, linen, breakfast service and slatted chair already
// exist in the promenade's batches. Borrow their transforms and GPU resources.
function furnishing(town:T.Group,seats:Seat[]){
  const group=new T.Group();
  const breakfast=town.getObjectByName("Levante · Colazione")!;
  const table=breakfast.clone();
  table.position.set(0,.836,0);
  // Place the tall vase on the camera side, below the sightline of the rear seats.
  table.rotation.y=Math.PI;
  table.scale.set(1.18,1,1.18);
  table.castShadow=false;
  group.add(table);
  const source=new T.Matrix4().makeRotationY(breakfast.rotation.y)
    .setPosition(breakfast.position.x,0,breakfast.position.z).invert();
  const scale=new T.Matrix4().makeScale(1.45,1,1.45);
  const chairs=seats.map(s=>
    new T.Matrix4().makeRotationY(s.yaw+Math.PI/2).setPosition(s.x,0,s.z)
      .multiply(new T.Matrix4().makeTranslation(-1.06,0,0)));
  const m=new T.Matrix4(),color=new T.Color();
  town.traverse(mesh=>{
    if(!(mesh instanceof T.InstancedMesh)||!["promenade · block","promenade · disc","promenade · post","Caffè · linen"].includes(mesh.name))return;
    const items:{matrix:T.Matrix4;tint:T.Color}[]=[];
    for(let i=0;i<mesh.count;i++){
      mesh.getMatrixAt(i,m);
      if(Math.abs(m.elements[12]-breakfast.position.x)>1.6||Math.abs(m.elements[14]-breakfast.position.z)>1.6)continue;
      m.premultiply(source);
      const [x,y,z]=m.elements.slice(12,15);
      if(y<0||y>1)continue;
      mesh.getColorAt(i,color);
      if(Math.abs(x)<.01&&Math.abs(z)<.01&&mesh.name!=="promenade · block"){
        items.push({matrix:m.clone().premultiply(scale),tint:color.clone()});
      } else if(Math.abs(x-1.06)<.35&&Math.abs(z)<.33&&/block|post/.test(mesh.name)){
        for(const pose of chairs)items.push({matrix:m.clone().premultiply(pose),tint:color.clone()});
      }
    }
    if(!items.length)return;
    const copy=new T.InstancedMesh(mesh.geometry,mesh.material,items.length);
    copy.receiveShadow=true;
    items.forEach(({matrix,tint},i)=>{copy.setMatrixAt(i,matrix);copy.setColorAt(i,tint)});
    group.add(copy);
  });
  return group;
}

function arrange(five:boolean,host:boolean){
  const ids=roster(five,host);
  const arc=ids.length===6?2.01:ids.length===5?1.88:1.68;
  return ids.map((id,i)=>{
    const a=arc*(2*i/(ids.length-1)-1);
    const r=1.37;
    return {id,x:Math.sin(a)*r,z:-Math.cos(a)*r,yaw:-a*.76,
      height:id==="pompom"?1.18:id==="zhongli"?1.74:1.58};
  });
}

export function Stage({shot,map,town}:{shot:Shot;map:HarborMap;town:T.Group}){
  const {frame,actor,five,host}=shot;
  const seats=useMemo(()=>arrange(five,host),[five,host]);
  const active=seats.find(s=>s.id===actor);
  const furniture=useMemo(()=>furnishing(town,seats),[town,seats]);
  useEffect(()=>()=>furniture.traverse(o=>{if(o instanceof T.InstancedMesh)o.dispose()}),[furniture]);
  const origin=useMemo(()=>{
    const {x,z}=map.landmarks.cafe;
    const yaw=.26+Math.PI;
    const pose={x:x+.35,z:z+1.89};
    return {pose,rotation:yaw,matrix:new T.Matrix4().makeRotationY(yaw).setPosition(pose.x,0,pose.z)};
  },[map]);
  const camera=useThree(s=>s.camera) as T.PerspectiveCamera;
  const track=useMemo(()=>({eye:new T.Vector3(),aim:new T.Vector3(),look:new T.Vector3(),head:new T.Vector3(),
    first:true,rect:frame.getBoundingClientRect(),half:0,reduce:matchMedia("(prefers-reduced-motion: reduce)").matches}),[frame]);
  useLayoutEffect(()=>{
    const bubble=frame.querySelector(".balloon");
    if(!bubble)return;
    const measure=()=>{track.half=bubble.getBoundingClientRect().width/2};
    const watch=new ResizeObserver(measure);
    measure();watch.observe(bubble);
    return ()=>watch.disconnect();
  },[frame,actor,track]);
  useLayoutEffect(()=>{
    const rect=()=>{track.rect=frame.getBoundingClientRect()};
    const watcher=new ResizeObserver(rect);
    watcher.observe(frame);
    window.addEventListener("resize",rect);
    const pose=camera.position.clone(),rotation=camera.quaternion.clone(),near=camera.near;
    return ()=>{
      watcher.disconnect();window.removeEventListener("resize",rect);
      camera.near=near;camera.clearViewOffset();camera.position.copy(pose);camera.quaternion.copy(rotation);
    };
  },[camera,track,frame]);
  useFrame(({size},dt)=>{
    const {x,y,width:w,height:h}=track.rect;
    if(w<2||h<2)return;
    const u=active?.x??0,v=active?.z??0;
    const alpha=track.first||track.reduce?1:1-Math.exp(-5.8*Math.min(.15,dt));
    const aspect=w/h;
    const scale=Math.max(4.78/aspect,3.27)*(active ? .93 : 1);
    const distance=scale*size.height/h/(2*Math.tan(camera.fov*Math.PI/360));
    const pitch=.303,angle=-.12*u;
    const offsetX=size.width/2-x-w/2,offsetY=size.height/2-y-h*.56;
    const view=camera.view;
    if(!view?.enabled||view.offsetX!==offsetX||view.offsetY!==offsetY||
      view.width!==size.width||view.height!==size.height)
      camera.setViewOffset(size.width,size.height,offsetX,offsetY,size.width,size.height);
    // Slide across the open side of the table. Keep the new speaker in view
    // while the camera catches up, even when skipping from one end to the other.
    track.aim.set(u*.24,.99,v*.17).applyMatrix4(origin.matrix);
    track.eye.set(distance*Math.cos(pitch)*Math.sin(angle)+u*.16,
      .99+distance*Math.sin(pitch),distance*Math.cos(pitch)*Math.cos(angle)+v*.17).applyMatrix4(origin.matrix);
    camera.position.lerp(track.eye,alpha);
    track.look.lerp(track.aim,alpha);
    // The virtual camera can sit behind the storefront on narrow screens.
    // Clip at the open aisle, leaving every chair and the terrace in front.
    const near=Math.max(.07,camera.position.distanceTo(track.look)-2.04);
    if(Math.abs(camera.near-near)>.001){camera.near=near;camera.updateProjectionMatrix()}
    camera.lookAt(track.look);camera.updateMatrixWorld();
    track.first=false;
    if(active){
      const point=track.head.set(u,active.id==="pompom"?1.8:active.height-.04,v)
        .applyMatrix4(origin.matrix).project(camera);
      const px=(point.x+1)*size.width/2-x;
      const py=(1-point.y)*size.height/2-y;
      const middle=T.MathUtils.clamp(px,track.half,w-track.half);
      frame.style.setProperty("--speaker-x",middle.toFixed(1)+"px");
      frame.style.setProperty("--tail",(px-middle).toFixed(1)+"px");
      frame.style.setProperty("--speaker-y",Math.min(h*.325,py).toFixed(1)+"px");
    }
  },-1);
  return <>
    <ActorShadows player={origin} low/>
    <group position={[origin.pose.x,0,origin.pose.z]} rotation-y={origin.rotation}>
      <primitive object={furniture} dispose={null}/>
      {seats.map(s=><group key={s.id} position={[s.x,s.id==="pompom" ? .545 : 0,s.z]} rotation-y={s.yaw}>
        <Suspense fallback={null}>
          <Character id={s.id} anim={s.id==="pompom"?actor===s.id?"talk":"idle":"chair"}
            height={s.height} portraitRange={18} color="#296d66" centerMotion shadowLayer={ACTOR_LAYER}/>
        </Suspense>
      </group>)}
    </group>
  </>;
}
