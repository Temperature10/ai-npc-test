import * as T from "three";
import { limestone } from "./fronts";
import { seaBreeze } from "./linen";
import type { HarborMap } from "../types";
import { DETAIL_LAYER } from "../townDetail";
import { canvas,random } from "./shared";
import { piazzaSites, towerSite, type Planter } from "./sites";

type Pose={x:number;y:number;z:number;angle:number;scale:number;seed:number};
const pose=(x:number,y:number,z:number,angle=0,scale=1,seed=1):Pose=>({x,y,z,angle,scale,seed});

function finish(time:{value:number},botanical:boolean) {
  const mat=new T.MeshStandardMaterial({vertexColors:true,side:T.DoubleSide,roughness:.79,envMapIntensity:1.26});
  mat.customProgramCacheKey=()=>botanical?"lido-leaves":"lido-stone";
  mat.onBeforeCompile=s=>{
    s.uniforms.windTime=time;
    s.vertexShader="uniform float windTime; varying vec4 vCraft;\n"+seaBreeze+s.vertexShader.replace("#include <begin_vertex>",`
      #include <begin_vertex>
      vCraft=vec4(position,uv.x);
      ${botanical ? `
        vec3 anchor=instanceMatrix[3].xyz;
        float phase=windTime*1.83+dot(anchor.xz,vec2(.62,.39))+position.y*1.8;
        float gust=.012*portWind(windTime,anchor.xz)+.007*sin(2.4*phase+position.x*4.);
        transformed.xz+=vec2(gust,.41*gust)*uv.y;
      `:""}
    `);
    s.fragmentShader="varying vec4 vCraft;\n"+s.fragmentShader
      .replace("#include <roughnessmap_fragment>",`
        #include <roughnessmap_fragment>
        roughnessFactor=mix(.78,.24,vCraft.w);
      `)
      .replace("#include <metalnessmap_fragment>",`
        #include <metalnessmap_fragment>
        metalnessFactor=vCraft.w;
        ${botanical ? "" : `
          vec3 p=vCraft.xyz*156.;
          float grain=fract(52.982*fract(dot(floor(p),vec3(.06711,.00583,.047))));
          diffuseColor.rgb*=1.+(grain-.5)*.29*(1.-smoothstep(.3,2.,length(fwidth(p))));
        `}
      `)
      .replace("#include <opaque_fragment>",`
        outgoingLight+=diffuseColor.rgb*${botanical?".18":".08"}+vCraft.w*(.03+.41*diffuseColor.rgb);
        #include <opaque_fragment>
      `);
  };
  return mat;
}

// Never allocate a mesh per flower or upload a city's worth of hidden
// vertices. Keep a small moving neighbourhood in each shared draw.
export function riviera(town:T.Group,kit:T.Object3D,map:HarborMap,pots:Planter[],green:(x:number,z:number)=>boolean) {
  const time={value:0};
  const enamel=finish(time,false), leaves=finish(time,true);
  function template(name:string) {
    const part=kit.getObjectByName(name) as T.Mesh;
    return part.geometry.clone();
  }
  const belfry=towerSite(map);
  let windClock:((stamp:string)=>void)|undefined;
  if(belfry){
    const tower=new T.Mesh(template("Campanile"),limestone());
    tower.name="Piazza · campanile";
    tower.position.set(belfry.x,belfry.y,belfry.z);
    tower.rotation.y=belfry.angle;
    tower.castShadow=tower.receiveShadow=true;
    town.add(tower);
    const hands=new T.InstancedMesh(new T.BoxGeometry(),new T.MeshStandardMaterial({
      color:0xffce78,roughness:.33,metalness:.52,emissive:0xc0853e,emissiveIntensity:.34
    }),8);
    tower.add(hands);
    const needle=new T.Object3D();
    hands.name="Piazza · clock hands";
    let last="";
    windClock=stamp=>{
      if(last===stamp)return;
      last=stamp;
      const [hour,min]=stamp.split(":").map(Number);
      if(!Number.isFinite(hour+min))return;
      const angles=[(hour+min/60)*Math.PI/6,min*Math.PI/30];
      for(let j=0;j<4;j++)for(let i=0;i<2;i++){
        const a=j*Math.PI/2;
        needle.rotation.set(0,a,-angles[i],"YXZ");
        needle.position.set(0,3.73,0);
        needle.translateZ(2.21+.238+i*.056);
        const length=i?1.1:.84;
        needle.translateY(length*.5-.15);
        needle.scale.set(i?.071:.11,length,.045);
        needle.updateMatrix();
        hands.setMatrixAt(2*j+i,needle.matrix);
      }
      hands.instanceMatrix.needsUpdate=true;
      hands.boundingSphere=null;
    };
  }
  const updates:((x:number,z:number,detail:number)=>void)[]=[];
  const dummy=new T.Object3D(),color=new T.Color();
  function place(name:string,placements:Pose[],limit=0,budget=placements.length,cast=true) {
    if(!placements.length)return;
    const mesh=new T.InstancedMesh(template(name),leaves,Math.min(placements.length,budget));
    mesh.name="Riviera · "+name;
    mesh.castShadow=cast;mesh.receiveShadow=true;
    if(limit)mesh.layers.set(DETAIL_LAYER);
    town.add(mesh);
    function update(x:number,z:number,detail:number){
      let count=0;
      const radius=limit*Math.min(detail,1.23);
      for(const p of placements) {
        const d=(x-p.x)**2+(z-p.z)**2;
        if(limit && d>radius*radius)continue;
        const falloff=limit?1-T.MathUtils.smoothstep(Math.sqrt(d)/radius,.78,1):1;
        if(falloff<.008)continue;
        dummy.position.set(p.x,p.y,p.z);dummy.rotation.y=p.angle;
        dummy.scale.setScalar(p.scale*falloff);dummy.updateMatrix();
        mesh.setMatrixAt(count,dummy.matrix);
        color.setRGB(p.seed,p.seed*.98+.02,p.seed*.87+.13);
        mesh.setColorAt(count++,color);
        if(count===budget)break;
      }
      mesh.count=count;
      mesh.instanceMatrix.needsUpdate=true;
      if(mesh.instanceColor)mesh.instanceColor.needsUpdate=true;
      mesh.boundingSphere=null;
      mesh.visible=!!count;
    }
    if(limit)updates.push(update);
    else update(0,0,1);
  }

  const {at,office}=piazzaSites(map);
  const counter=new T.Mesh(template("Counter"),enamel);
  counter.position.y=1.102;
  counter.castShadow=counter.receiveShadow=true;
  counter.name="Bottega · macchina per scrivere";
  town.getObjectByName(map.landmarks.agency.name)!.add(counter);
  const rand=random(27159);
  const pink:Pose[]=[],white:Pose[]=[];
  const citrus:Pose[]=[];
  for(const side of [-1,1]){
    const [u,v]=at(side*3.093,1.986);
    citrus.push(pose(u,.106,v,side*.94,1,side<0?.87:1.02));
    for(let i=0;i<2;i++){
      const [x,z]=at(side*(2.59+i*.67),2.019);
      (i?pink:white).push(pose(x,3.48,z,office.yaw,.77+.32*i));
    }
    const [x,z]=at(side*3.72,1.54);
    pink.push(pose(x,3.44,z,office.yaw+side*1.49,1.1));
  }
  const geraniums:Pose[]=[];
  for(const {x,z,tree} of pots){
    // Both clay rims stay within the original planter's 42.5 cm radius.
    (tree?citrus:geraniums).push(pose(x,-.018,z,x*1.71+z*.34,tree?1.16:1.09,.93+.11*Math.sin(z)));
  }
  place("Lemon",citrus);
  place("Geranium",geraniums);
  const mat=new T.Matrix4();
  // Attach drooping flowers at the rail or existing planter, clear of doors.
  const fill=(name:string,stride:number)=>{
    const group=town.getObjectByName(name) as T.InstancedMesh;
    for(let i=0;i<group.count;i+=stride){
      group.getMatrixAt(i,mat);
      const a=mat.elements, y=a[13];
      if(y<.61||y>9.8||rand()>(stride===3?.59:.8))continue;
      const angle=Math.atan2(a[8],a[10]);
      const scale=stride===3?.65+rand()*.39:.83+rand()*.54;
      (rand()>.72?white:pink).push(pose(a[12]+.021*Math.sin(angle),y+(stride===3?-.058:.81),
        a[14]+.021*Math.cos(angle),angle,scale,.76+.31*rand()));
    }
  };
  fill("Geraniums",3);fill("Gallery · wrought iron",1);
  place("Bougainvillea",pink,31,65,false);
  place("Jasmine",white,31,44,false);

  const beds:Pose[][]=[[],[],[]];
  // The pathfinding grid marks the flower beds as blocked. Use the
  // real land polygon and the paving mask, independent of walkability.
  const bank=canvas(1);
  bank.beginPath();
  for(const p of map.shore.concat([[145,-250],[-250,-250],[-250,255],[256,255]]))bank.lineTo(p[0],p[1]);
  bank.closePath();
  const patches=Object.values(map.landmarks);
  const seats=map.collision?.fixtures.filter(f=>f[3]&&f[3]!=="agency"&&f[3]!=="fountain")??[];
  for(let j=0;j<23700;j++){
    const patch=patches[j%patches.length];
    const x=j<14800?-64+rand()*88:patch.x+36*(rand()-.5);
    const z=j<14800?-44+rand()*92:patch.z+36*(rand()-.5);
    if(!green(x,z)||!bank.isPointInPath(x,z))continue;
    const cluster=Math.sin(.82*x+.41*z)+Math.sin(1.39*z-.52*x);
    const nearEdge=!green(x+.7,z)||!green(x-.7,z)||!green(x,z+.7)||!green(x,z-.7);
    const species=cluster>.52?1:cluster<-.84?2:0;
    const n=nearEdge?5:3;
    for(let k=0;k<n;k++){
      const px=x+rand()-.5,pz=z+rand()-.5;
      if(!green(px,pz)||!bank.isPointInPath(px,pz))continue;
      if(seats.some(([[u,v],,r])=>(px-u)**2+(pz-v)**2<(.66+r)**2))continue;
      const family=k===0 || k===1&&nearEdge?species:0;
      beds[family].push(pose(px,-.008,pz,rand()*6.28,(.54+rand()*.72)*(nearEdge?.8:1),.61+rand()*.36));
    }
  }
  place("Brush",beds[0],21,1450,false);
  place("Lavender",beds[1],29,290,false);
  place("Daisies",beds[2],25,172,false);
  let u=Infinity,v=Infinity,q=0;
  return (t:number,x:number,z:number,detail:number,stamp:string)=>{
    time.value=t;
    windClock?.(stamp);
    if(detail===q && (x-u)**2+(z-v)**2<.64)return;
    u=x;v=z;q=detail;
    for(const update of updates)update(x,z,detail);
  };
}
