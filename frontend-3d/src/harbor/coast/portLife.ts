import * as T from "three";
import { cafeLinen,lifebuoys } from "./wharf";
import type { HarborMap, Pair } from "../types";
import { Batch,canvas,painted,surface } from "./shared";

type Spot={x:number;z:number;yaw:number};
const near=(x:number,z:number,p:Spot,r:number)=>(x-p.x)**2+(z-p.z)**2<r*r;

// Read placements from this client's promenade, including runtime seat moves.
// Everything is compacted before the first upload. Shared C1 data stays intact.
export function stalls(town:T.Group,map:HarborMap){
  const front=town.getObjectByName("Portofino · waterfront")!;
  const {shop,workshop}=map.landmarks;
  const cart={x:shop.x-5,z:shop.z+4,yaw:2.37};
  const instrument={x:workshop.x-1.5,z:workshop.z+1.3,yaw:.7};
  const tables:Spot[]=[],benches:Spot[]=[];
  const m=new T.Matrix4(),col=new T.Color();
  const hoops:Spot[]=[];
  for(const type of ["disc","block","hoop"]){
    const mesh=front.getObjectByName("promenade · "+type) as T.InstancedMesh;
    for(let i=0;i<mesh.count;i++){
      mesh.getMatrixAt(i,m);
      const e=m.elements,x=e[12],z=e[14],yaw=Math.atan2(e[8],e[10]);
      if(type==="hoop" && Math.abs(e[13]-1.27)<.001 && Math.abs(e[5]-.92)<.001)hoops.push({x,z,yaw});
      if(type==="disc"&&Math.abs(e[13]-.81)<.002&&Math.abs(e[5]-.035)<.002)tables.push({x,z,yaw});
      if(type==="block"&&Math.abs(e[13]-.48)<.002&&Math.abs(Math.hypot(e[0],e[2])-2.22)<.003
        &&!benches.some(b=>near(x,z,b,.64)))
        benches.push({x:x+.234*Math.sin(yaw),z:z+.234*Math.cos(yaw),yaw});
    }
  }
  for(const mesh of front.children){
    if(!(mesh instanceof T.InstancedMesh))continue;
    let kept=0;
    for(let i=0;i<mesh.count;i++){
      mesh.getMatrixAt(i,m);
      const e=m.elements,x=e[12],y=e[13],z=e[14];
      if(y<2.51&&near(x,z,cart,1.46)||y<1.75&&near(x,z,instrument,.747))continue;
      if(mesh.name==="promenade · hoop"&&Math.abs(y-1.27)<.001&&Math.abs(e[5]-.92)<.001)continue;
      if(mesh.name==="promenade · block" && Math.abs(e[5]-.107*.92)<.001 && hoops.some(p=>near(x,z,p,.45)))continue;
      if(mesh.name==="promenade · block" && Math.abs(e[5]-.168*.92)<.001 && hoops.some(p=>near(x,z,p,.45)))continue;
      if(y>.833&&y<1.3&&tables.some(p=>near(x,z,p,.58)))continue;
      mesh.getColorAt(i,col);mesh.setMatrixAt(kept,m);mesh.setColorAt(kept++,col);
    }
    mesh.count=kept;mesh.boundingSphere=null;
  }
  lifebuoys(town,hoops);
  cafeLinen(town,tables);
  return {cart,instrument,tables,benches};
}

function coating(time:T.IUniform<number>){
  const material=new T.MeshStandardMaterial({vertexColors:true,side:T.DoubleSide,roughness:.67,envMapIntensity:1.36});
  material.onBeforeCompile=s=>{
    s.uniforms.breeze=time;
    s.vertexShader="uniform float breeze; varying vec4 localFinish;\n"+s.vertexShader.replace("#include <begin_vertex>",`
      #include <begin_vertex>
      localFinish=vec4(position,uv.x);
      transformed.xz+=uv.y*vec2(.021,.045)*sin(breeze*2.31+position.x*6.);
    `);
    s.fragmentShader="varying vec4 localFinish;\n"+s.fragmentShader
      .replace("#include <roughnessmap_fragment>",`
        #include <roughnessmap_fragment>
        roughnessFactor=mix(.79,.21,smoothstep(.015,.54,localFinish.a));
      `).replace("#include <metalnessmap_fragment>",`
        #include <metalnessmap_fragment>
        metalnessFactor=localFinish.a;
        vec3 p=localFinish.xyz*511.;
        float fleck=fract(52.981*fract(dot(floor(p),vec3(.06711,.00583,.047))));
        float brushed=.04*sin(p.y*.59+sin(.082*p.x+1.72*p.z))*sin(p.y*.185);
        diffuseColor.rgb*=1.+((fleck-.5)*.28+brushed)*(1.-smoothstep(.6,4.,length(fwidth(p))));
      `).replace("#include <opaque_fragment>",`
        outgoingLight+=diffuseColor.rgb*(.093+.57*metalnessFactor)+metalnessFactor*.029;
        #include <opaque_fragment>
      `);
  };
  return material;
}

function placard(parent:T.Object3D,text:string,w:number,h:number,p:[number,number,number],yaw=0){
  const ctx=canvas(1024,192);
  ctx.fillStyle="#123e42";ctx.fillRect(0,0,1024,192);
  ctx.lineWidth=5;ctx.strokeStyle="#dda456";ctx.strokeRect(10,10,1004,172);
  ctx.lineWidth=2;ctx.strokeRect(20,20,984,152);
  ctx.fillStyle="#ffecb5";ctx.textAlign="center";ctx.textBaseline="middle";
  ctx.font="bold 91px Georgia, 'Microsoft YaHei', serif";ctx.letterSpacing="7px";
  ctx.fillText(text,512,100,811);
  for(const x of [65,959]){
    ctx.save();ctx.translate(x,96);ctx.rotate(Math.PI/4);ctx.fillRect(-12,-12,24,24);ctx.restore();
  }
  const label=new T.Mesh(new T.PlaneGeometry(w,h),new T.MeshStandardMaterial({map:painted(ctx),roughness:.47}));
  label.position.set(...p);label.rotation.y=yaw;
  parent.add(label);
}

export function morning(town:T.Group,kit:T.Object3D,map:HarborMap,sites:ReturnType<typeof stalls>){
  const time={value:0},finish=coating(time);
  function part(name:string,site:Spot,y:number,scale=1,parent:T.Object3D=town){
    const geo=(kit.getObjectByName(name) as T.Mesh).geometry;
    const obj=new T.Mesh(geo,finish);
    obj.name="Levante · "+name;
    obj.castShadow=obj.receiveShadow=true;
    obj.position.set(site.x,y,site.z);obj.rotation.y=site.yaw;obj.scale.setScalar(scale);
    parent.add(obj);
    return obj;
  }
  // Clone once per prototype so teardown cannot release the GLTF cache.
  const library=new Map<string,T.BufferGeometry>();
  function instance(name:string,site:Spot,y:number,scale=1,parent:T.Object3D=town){
    const o=part(name,site,y,scale,parent);
    if(!library.has(name))library.set(name,o.geometry.clone());
    o.geometry=library.get(name)!;
    return o;
  }
  const merc=instance("Mercato",sites.cart,-.011);
  placard(merc,"CURIOSITÀ   ·   奇物摊",1.62,.233,[0,1.922,.69]);
  const scope=instance("Osservatorio",sites.instrument,-.006);
  placard(scope,"OSSERVATORIO",.408,.063,[0,.652,-.301],Math.PI);
  const dock=map.landmarks.pier;
  const post=instance("Posta",{x:dock.x-2.64,z:dock.z-2.72,yaw:.43},.132,.86);
  placard(post,"POSTA",.33,.068,[0,.089,.162]);
  for(const [i,t] of sites.tables.entries()){
    // Leave one table cleared after service.
    if(i===1)continue;
    instance("Colazione",t,.834);
  }
  const shop=town.getObjectByName(map.landmarks.agency.name)!;
  instance("Lettera",{x:-.083,z:1.614,yaw:0},1.103,1,shop);
  jetty(town,map,sites.benches);
  return (seconds:number)=>{time.value=seconds};
}

function jetty(town:T.Group,map:HarborMap,benches:Spot[]){
  const wood=new Batch(new T.BoxGeometry(),new T.MeshStandardMaterial({
    map:surface("wood_planks"),normalMap:surface("wood_planks",true),roughness:.68,normalScale:new T.Vector2(.42,.42)
  }));
  const casting=new Batch(new T.CylinderGeometry(.5,.5,1,16),new T.MeshStandardMaterial({roughness:.46,metalness:.43}));
  const rings=new Batch(new T.TorusGeometry(.5,.045,5,24),new T.MeshStandardMaterial({roughness:.56,metalness:.39}));
  const {cafe,bench,pier}=map.landmarks;
  for(const [x,z,a,w,d] of [[cafe.x+1,cafe.z+5,.26,11,5.1],[bench.x,bench.z,.61,12,3.94],[pier.x,pier.z,.16,10,4.65]]){
    const c=Math.cos(a),s=Math.sin(a),at=(u:number,v:number):Pair=>[x+u*c+v*s,z-u*s+v*c];
    for(const sign of [-1,1]){
      const [xx,zz]=at(0,sign*d/2);
      wood.add(xx,-.082,zz,w+.16,.169,.132,0x916649,a);
      for(let i=0;i<=5;i++){
        const u=(i/5-.5)*(w-.31);
        const [px,pz]=at(u,sign*(d/2-.13));
        casting.add(px,-.428,pz,.265,.91,.265,0x593829,a);
        for(const h of [-.26,-.162,-.056])casting.add(px,h,pz,.278,.043,.278,0x373b33,a);
        const [bx,bz]=at(u,sign*(d/2+.056));
        for(const y of [-.126,-.042])casting.add(bx,y,bz,.044,.05,.044,0x594d32,a,Math.PI/2);
      }
    }
  }
  // Keep the real contact plane and seat width, filigree below the armrests only.
  for(const {x,z,yaw:a} of benches){
    const s=Math.sin(a),c=Math.cos(a);
    for(const sign of [-1,1]){
      const u=sign*.874;
      for(const [v,r,y] of [[-.105,.171,.624],[.06,.123,.604],[.155,.067,.637]])
        rings.add(x+u*c+v*s,y,z-u*s+c*v,r,r,r,0x265556,a+Math.PI/2);
      for(const v of [-.261,.167]){
        const px=x+u*c+s*v,pz=z-u*s+c*v;
        casting.add(px,.017,pz,.147,.068,.147,0x202e32,a);
        casting.add(px,.058,pz,.113,.026,.113,0x997446,a);
      }
    }
    placard(town,"PORTO   ✧   LEVANTE",.53,.083,[x-.223*s,.786,z-.223*c],a);
    wood.add(x-.25*s,.786,z-.25*c,.615,.112,.046,0xb98d5c,a);
  }
  wood.finish(town,"Timber piles · support courses");
  casting.finish(town,"Iron collars · lower tide");
  rings.finish(town,"Cast iron · scrollwork");
}
