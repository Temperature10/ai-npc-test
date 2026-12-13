import * as T from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import { ACTOR_LAYER } from "../coast/Shadows";

const ink=0x203039, leather=0x42251e, rubber=0x191d22, cream=0xffefcb, brass=0xd99746;
const racing=0xb63228, sea=0x096667, teak=0xb26a37, ivory=0xf5e2ad;
type XYZ=[number,number,number];
const vec=(p:XYZ)=>new T.Vector3(...p);
const half=Math.PI/2;
const zAxis=new T.Vector3(0,1,0);

// One vertex-coloured batch per moving part and finish. No per-frame geometry work.
class Coachwork {
  bins=new Map<number,T.BufferGeometry[]>();
  add(geo:T.BufferGeometry,colour:number,finish=0){
    const g=geo.index?geo.toNonIndexed():geo;
    if(g!==geo)geo.dispose();
    g.deleteAttribute("uv");
    if(!g.hasAttribute("normal"))g.computeVertexNormals();
    const c=new T.Color(colour),rgb=new Float32Array(g.attributes.position.count*3);
    for(let i=0;i<rgb.length;i+=3)c.toArray(rgb,i);
    g.setAttribute("color",new T.BufferAttribute(rgb,3));
    if(!this.bins.has(finish))this.bins.set(finish,[]);
    this.bins.get(finish)!.push(g);
  }
  box(p:XYZ,size:XYZ,colour:number,r=.012,angle:XYZ=[0,0,0],finish=0){
    const g=r?new RoundedBoxGeometry(...size,1,r):new T.BoxGeometry(...size);
    this.add(g.rotateX(angle[0]).rotateY(angle[1]).rotateZ(angle[2]).translate(...p),colour,finish);
  }
  rod(a:XYZ,b:XYZ,r:number,col:number,finish=0,count=10){
    const v=vec(b).sub(vec(a)),m=vec(a).lerp(vec(b),.5);
    const g=new T.CylinderGeometry(r,r,v.length(),count);
    g.applyQuaternion(new T.Quaternion().setFromUnitVectors(zAxis,v.normalize()));
    this.add(g.translate(m.x,m.y,m.z),col,finish);
  }
  strip(a:XYZ,b:XYZ,c:XYZ,d:XYZ,col:number,finish=0){
    const g=new T.BufferGeometry();
    g.setAttribute("position",new T.Float32BufferAttribute([...a,...b,...c,...a,...c,...d],3));
    this.add(g,col,finish);
  }
  finish(){
    const group=new T.Group();
    this.bins.forEach((parts,f)=>{
      const mat=new T.MeshStandardMaterial({vertexColors:true,roughness:[.72,.29,.36][f],
        metalness:[.02,.16,.58][f],side:T.DoubleSide});
      const mesh=new T.Mesh(mergeGeometries(parts),mat);
      mesh.receiveShadow=true;
      mesh.layers.enable(ACTOR_LAYER);
      group.add(mesh);
      for(const part of parts)part.dispose();
    });
    return group;
  }
}

function tyre(){
  const b=new Coachwork();
  b.add(new T.TorusGeometry(.167,.062,10,28).rotateY(half).scale(1.35,1,1),rubber);
  b.rod([-.074,0,0],[.074,0,0],.175,ink,0,28);
  for(const s of [-1,1]){
    b.add(new T.TorusGeometry(.132,.013,6,24).rotateY(half).translate(.082*s,0,0),ivory,1);
    for(let i=0;i<6;i++){
      const a=i*Math.PI/3;
      b.rod([s*.09,0,0],[s*.082,.126*Math.cos(a),.126*Math.sin(a)],.015,brass,2,7);
    }
    b.rod([.08*s,0,0],[.112*s,0,0],.046,cream,1);
    b.rod([.11*s,0,0],[.123*s,0,0],.028,racing,1);
  }
  return b.finish();
}

export function kart(){
  const b=new Coachwork();
  b.box([0,.212,0],[1.26,.127,1.96],ink,.05);
  b.box([0,.29,.615],[1.21,.135,.72],racing,.05,[-.08,0,0],1);
  b.box([0,.335,.83],[1.17,.17,.42],racing,.072,[.16,0,0],1);
  b.box([0,.34,-.825],[1.18,.285,.48],racing,.06,[0,0,0],1);
  b.box([0,.22,-1.065],[1.44,.11,.1],rubber,.042);
  b.box([0,.22,1.072],[1.44,.11,.1],rubber,.042);
  b.box([0,.35,-1.078],[.63,.15,.024],ink);
  for(let i=-2;i<=2;i++)b.box([0,.35+i*.025,-1.096],[.53,.01,.015],brass,0);
  b.rod([0,.22,-.99],[0,.22,-1.19],.06,0xababac,2,20);
  b.rod([0,.22,-1.18],[0,.22,-1.194],.045,ink);
  b.rod([.335,.315,.55],[.335,.695,.23],.026,brass,2);
  b.rod([-.57,.58,.26],[-.12,.58,.26],.024,leather);
  const wheels:{turn:T.Group;spin:T.Group;front:boolean}[]=[];
  const root=new T.Group(),wheel=tyre();
  for(const s of [-1,1]){
    const u=.338*s;
    b.box([u,.336,-.19],[.55,.105,.54],leather,.048);
    b.box([u,.585,-.435],[.52,.55,.125],ink,.055,[-.16,0,0]);
    b.box([u,.602,-.395],[.43,.49,.1],leather,.04,[-.16,0,0]);
    for(const t of [-1,1]){
      const turn=new T.Group(),spin=wheel.clone();
      turn.position.set(.695*s,.247,t*.721);
      turn.add(spin);root.add(turn);wheels.push({turn,spin,front:t>0});
      b.rod([s*.43,.25,t*.72],[s*.69,.25,t*.72],.042,ink);
      b.rod([s*.56,.235,t*1.086],[s*.78,.235,t*.952],.044,rubber);
      b.rod([u+t*.232,.39,-.23],[u+t*.22,.72,-.38],.039,leather);
      b.rod([u+t*.189,.412,-.475],[u+t*.189,.805,-.534],.012,brass,2);
    }
    b.box([s*.674,.336,0],[.15,.285,.82],racing,.063,[0,0,0],1);
    b.box([s*.749,.35,0],[.008,.085,.615],cream,.001);
    b.box([s*.462,.365,.99],[.19,.107,.09],cream,.04,[0,0,0],1);
    b.box([s*.104,.437,.812],[.087,.014,.35],cream,0,[.16,0,0]);
    b.box([s*.12,.486,-.824],[.085,.01,.38],cream,0);
    b.box([s*.433,.381,-1.066],[.18,.1,.03],brass,.014);
    b.rod([s*.435,.37,-.87],[s*.435,.648,-.928],.021,ink);
  }
  // Clamped instrument case behind the passenger. Handle within reach over the bolster.
  b.box([-.345,.595,-.68],[.484,.208,.275],sea,.027);
  b.box([-.345,.701,-.68],[.489,.043,.278],0x285258,.017);
  for(const u of [-.51,-.18]){
    b.box([u,.609,-.68],[.027,.241,.292],brass,.006);
    b.rod([u,.713,-.68],[u,.786,-.68],.014,brass,2);
  }
  b.rod([-.51,.786,-.68],[-.18,.786,-.68],.022,leather);
  for(const x of [.216,.46,-.216,-.46]){
    b.box([x,.37,.472],[.133,.035,.224],rubber,.012,[-.22,0,0]);
    for(let j=-2;j<=2;j++)b.box([x,.394+j*.008,.472+.039*j],[.12,.012,.013],ink,0);
  }
  // Low rear aerofoil with two enamel racing stripes.
  b.box([0,.657,-.93],[1.28,.054,.212],racing,.022,[-.083,0,0],1);
  for(const s of [-1,1]){
    b.box([s*.128,.683,-.93],[.091,.01,.21],cream,0,[-.083,0,0]);
    b.box([s*.626,.668,-.93],[.021,.126,.26],ink,.01);
  }
  root.add(b.finish());
  const hub=new T.Group(),rim=new Coachwork();
  rim.add(new T.TorusGeometry(.172,.018,8,32),leather);
  for(let i=0;i<3;i++){
    const a=i*2*Math.PI/3+.49;
    rim.rod([0,0,0],[.166*Math.cos(a),.166*Math.sin(a),0],.013,brass,2);
  }
  rim.rod([0,0,-.025],[0,0,.025],.04,cream,1);
  const steering=rim.finish();hub.rotation.x=-.45;hub.position.set(.335,.695,.23);
  hub.add(steering);root.add(hub);
  const lamps=new T.MeshStandardMaterial({color:0xe02b13,emissive:0xff2200,emissiveIntensity:.3});
  const lens=new RoundedBoxGeometry(.152,.073,.032,2,.016);
  for(const s of [-1,1]){
    const lamp=new T.Mesh(lens,lamps);lamp.position.set(s*.433,.381,-1.09);root.add(lamp);
  }
  return {root,steering,wheels,lamps,brace:0};
}

function paddle(s:number){
  const b=new Coachwork();
  b.rod([-.411*s,0,0],[1.18*s,0,0],.024,teak);
  b.rod([-.419*s,0,0],[-.275*s,0,0],.031,leather);
  b.rod([-.12*s,0,0],[.068*s,0,0],.033,brass,2);
  b.box([1.04*s,0,0],[.422,.156,.045],ivory,.022);
  b.box([1.13*s,0,0],[.105,.158,.047],racing,.012);
  b.box([1.197*s,0,0],[.022,.158,.047],sea,.01);
  return b.finish();
}

export function dinghy(){
  const hull=new Coachwork();
  // Marine sections from the square transom to the turned up stem.
  const sections=[
    [-1.89,.327,.45],[-1.62,.493,.407],[-1.2,.602,.393],[-.62,.668,.382],
    [0,.689,.374],[.58,.653,.389],[1.1,.555,.425],[1.55,.365,.482],[1.84,.152,.545],[1.99,.018,.61]
  ];
  const bands=[[-.16,.55],[.05,.82],[.27,.96],[.29,.97],[.35,.997],[.39,1]];
  const point=(i:number,j:number,s:number):XYZ=>{
    const [z,w,y]=sections[i],[h,width]=bands[j];
    return [w*width*s,h+(y-.39)*(h+.16)/.55,z];
  };
  for(const s of [-1,1]){
    for(let i=0;i<sections.length-1;i++){
      for(let j=0;j<bands.length-1;j++){
        hull.strip(point(i,j,s),point(i+1,j,s),point(i+1,j+1,s),point(i,j+1,s),
          [ink,sea,brass,cream,sea][j],1);
      }
      hull.rod(point(i,5,s),point(i+1,5,s),.036,teak,1);
      hull.rod(point(i,2,s),point(i+1,2,s),.012,ivory);
      hull.rod(point(i,0,s),point(i,5,s),.029,teak);
    }
    hull.rod([s*.26,.442,-1.77],[s*.45,.425,-1.56],.021,brass,2);
  }
  for(const i of [0,sections.length-1]){
    hull.strip(point(i,0,-1),point(i,0,1),point(i,5,1),point(i,5,-1),sea,1);
    hull.rod(point(i,5,-1),point(i,5,1),.035,teak);
  }
  for(let i=0;i<sections.length-1;i++){
    hull.strip(point(i,0,-1),point(i,0,1),point(i+1,0,1),point(i+1,0,-1),ink);
    if(i===0||i>=7)hull.strip(point(i,5,-1),point(i,5,1),point(i+1,5,1),point(i+1,5,-1),teak);
  }
  for(let i=-4;i<=4;i++) {
    hull.box([i*.102,.045,-.03],[.098,.042,3.29-.21*Math.abs(i)],[teak,0xbe7540,0xa7612a][(i+6)%3],.005);
  }
  // A rolled mooring line at the stern, plus a small brass cleat.
  for(let j=0;j<4;j++)hull.add(new T.TorusGeometry(.065+j*.019,.012,5,24).rotateX(half).translate(0,.47,-1.735),ivory);
  hull.rod([0,.519,1.644],[0,.602,1.644],.032,brass,2);
  hull.rod([-.1,.602,1.644],[.1,.602,1.644],.023,brass,2);
  const oars:{s:number;row:number;pivot:T.Group}[]=[];
  const root=new T.Group();
  for(const [row,z] of [-.68,.62].entries()){
    hull.box([0,.327,z],[1.22,.058,.284],teak,.019);
    hull.box([0,.374,z],[.65,.064,.318],0xd29655,.03);
    for(const s of [-1,1]){
      const lock:XYZ=[s*(row?.602:.684),.491,z+.275];
      hull.rod([lock[0],.355,lock[2]],lock,.028,brass,2);
      hull.add(new T.TorusGeometry(.052,.011,6,16).rotateY(half).translate(...lock),brass,2);
      const pivot=paddle(s);
      pivot.position.set(...lock);pivot.rotation.order="YXZ";
      root.add(pivot);oars.push({s,row,pivot});
      hull.rod([s*.5,.35,z],[s*.5,.367,z],.019,brass,2);
    }
  }
  root.add(hull.finish());
  return {root,oars};
}

export function disposeVehicle(root:T.Group){
  const materials=new Set<T.Material>(),geometries=new Set<T.BufferGeometry>();
  root.traverse(o=>{
    if(o instanceof T.Mesh){
      geometries.add(o.geometry);
      (Array.isArray(o.material)?o.material:[o.material]).forEach(m=>materials.add(m));
    }
  });
  materials.forEach(m=>m.dispose());
  geometries.forEach(g=>g.dispose());
}
