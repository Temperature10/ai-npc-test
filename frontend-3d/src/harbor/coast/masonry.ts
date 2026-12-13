import * as T from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import { Batch, canvas, painted, random, surface } from "./shared";

const iron=0x243232, cream=0xf0dab4;
const white=new T.Color(0xf4ead8);

function timberWindow(){
  const rails:T.BoxGeometry[]=[];
  for(const x of [-.487,0,.487])rails.push(new T.BoxGeometry(x===0?.03:.049,1,.055).translate(x,0,.025));
  for(const y of [-.48,-.196,.17,.48])rails.push(new T.BoxGeometry(.95,.026,.042).translate(0,y,.019));
  const geo=mergeGeometries(rails);rails.forEach(r=>r.dispose());return geo;
}

// Soft occlusion under the cornice and beside window reveals. The darker
// timber and projecting sill stay independent of the wall's weathering layer.
function recess(){
  const ctx=canvas(256,256);
  ctx.fillStyle="#190f08";
  ctx.shadowBlur=14;ctx.shadowColor="#1c0c08e9";ctx.shadowOffsetY=6;ctx.shadowOffsetX=-5;
  ctx.fillRect(28,24,193,201);
  ctx.fillRect(36,25,182,196);
  const streaks=random(473);
  for(let i=0;i<22;i++){
    ctx.fillStyle="#40221015";
    ctx.fillRect(43+streaks()*165,219,2+streaks()*5,streaks()*25);
  }
  ctx.clearRect(38,32,180,192);
  return new T.MeshBasicMaterial({map:painted(ctx),depthWrite:false,transparent:true,opacity:.74});
}

function archStone(){
  const geo:T.ExtrudeGeometry[]=[];
  for(let i=0;i<11;i++){
    const a=i*Math.PI/11+.007,b=(i+1)*Math.PI/11-.007;
    const shape=new T.Shape();
    shape.moveTo(.50*Math.cos(a),.36*Math.sin(a));
    shape.lineTo(.604*Math.cos(a),.485*Math.sin(a));
    shape.lineTo(.604*Math.cos(b),.485*Math.sin(b));
    shape.lineTo(.50*Math.cos(b),.36*Math.sin(b));
    shape.closePath();
    geo.push(new T.ExtrudeGeometry(shape,{depth:i===5?.213:.156,bevelEnabled:false}));
  }
  const g=mergeGeometries(geo);geo.forEach(s=>s.dispose());return g;
}

// A curved cap over the clay fascia. Dark inner barrel and a lighter lip
// on each exposed end. The same profile runs across eaves and along ridges.
function pantile(){
  const vertices:number[]=[],tints:number[]=[],indices:number[]=[];
  for(const [z,r,k] of [[-.5,.374,.23],[-.5,.5,.91],[.5,.5,1],[.5,.374,.25]]){
    for(let j=0;j<=6;j++){
      const a=Math.PI*j/6;
      vertices.push(r*Math.cos(a),r*Math.sin(a),z);
      tints.push(k,k,k);
    }
  }
  for(let band=0;band<4;band++)for(let j=0;j<6;j++){
    const a=band*7+j,b=((band+1)%4)*7+j;
    indices.push(a,a+1,b,b,a+1,b+1);
  }
  const g=new T.BufferGeometry();
  g.setAttribute("position",new T.Float32BufferAttribute(vertices,3));
  g.setAttribute("color",new T.Float32BufferAttribute(tints,3));
  g.setIndex(indices);g.computeVertexNormals();
  return g;
}

// A single profiled balustrade reused by balconies with varying spans.
function ironwork(){
  const parts:T.BufferGeometry[]=[];
  for(let i=0;i<=10;i++){
    const x=i/10-.5;
    parts.push(new T.CylinderGeometry(.006,.006,.83,5,1,true).translate(x,.415,0));
    if(i%2===1)parts.push(new T.TorusGeometry(.06,.006,3,10).scale(.64,1.78,1).translate(x,.444,0));
    if(!(i%2))parts.push(new T.SphereGeometry(.022,4,3).scale(.65,1.68,1).translate(x,.68,0));
  }
  for(const y of [.079,.186,.707,.855])parts.push(new T.BoxGeometry(1.013,y===.855?.039:.017,.036).translate(0,y,0));
  const g=mergeGeometries(parts);parts.forEach(p=>p.dispose());return g;
}

// Apply milled detail with metre-scale grain independent of the box aspect.
export function cutStone(){
  const mat=new T.MeshStandardMaterial({map:surface("rough_plaster_03"),roughness:.81});
  mat.onBeforeCompile=s=>{
    s.vertexShader=s.vertexShader.replace("#include <uv_vertex>",`
      #include <uv_vertex>
      vec3 p=(instanceMatrix*vec4(position,1.)).xyz;
      vMapUv=vec2(p.x*.41+p.z*.375, p.y*.61+p.z*.093-p.x*.046);
    `);
    s.fragmentShader=s.fragmentShader.replace("#include <map_fragment>",`
      vec3 rawStone=texture2D(map,vMapUv).rgb;
      diffuseColor.rgb*=.58+.89*rawStone;
    `);
  };
  return mat;
}

export function masonry(parent:T.Group,trim:T.InstancedMesh){
  const rand=random(439),profile=new Batch(timberWindow(),new T.MeshStandardMaterial({roughness:.69}));
  const stone=cutStone();
  const tiles=new Batch(pantile(),new T.MeshLambertMaterial({vertexColors:true,side:T.DoubleSide}));
  const clay=random(501),origin=new T.Vector3(),size=new T.Vector3();
  const rotate=new T.Quaternion().setFromAxisAngle(T.Object3D.DEFAULT_UP,Math.PI*.5);
  const turn=new T.Quaternion(),piece=new T.Matrix4();
  const dressing=new Batch(new T.BoxGeometry(),stone);
  const pipe=new Batch(new T.CylinderGeometry(.5,.5,1,9),new T.MeshStandardMaterial({roughness:.52,metalness:.38}));
  const drop=new Batch(new T.PlaneGeometry(),recess());
  const arch=new Batch(archStone(),stone);
  const lunette=new Batch(new T.CircleGeometry(.5,24,0,Math.PI),new T.MeshStandardMaterial({metalness:.22,roughness:.24}));
  const balcony=new Batch(ironwork(),new T.MeshStandardMaterial({metalness:.56,roughness:.48}));
  const hardware=new Batch(new T.BoxGeometry(),new T.MeshStandardMaterial({metalness:.25,roughness:.52}));
  const m=new T.Matrix4(),p=new T.Vector3(),q=new T.Quaternion(),scale=new T.Vector3();
  const existing:T.Vector3[]=[];
  const color=new T.Color();
  for(let i=0;i<trim.count;i++){
    trim.getMatrixAt(i,m);m.decompose(p,q,scale);
    const yaw=Math.atan2(m.elements[8],m.elements[10]),nx=Math.sin(yaw),nz=Math.cos(yaw);
    const x=p.x,z=p.z,w=scale.x;
    if(Math.abs(scale.z-.84)<.002&&Math.abs(scale.y-.18)<.002)existing.push(p.clone());
    // Recover the roof beams generated for each plot, including concave
    // lots. Use the source pitch and endpoints, never a second footprint.
    const verge=Math.abs(scale.z-.34)<.001&&Math.abs(scale.y-.15)<.001;
    const ridge=Math.abs(scale.z-.24)<.001&&Math.abs(scale.y-.16)<.001;
    if((verge||ridge)&&w>.45&&p.y>3.6){
      const cap=ridge||Math.abs(m.elements[1]/w)>.064;
      const count=Math.max(1,Math.round(w/(cap?.417:.235)));
      turn.copy(q);
      if(cap)turn.multiply(rotate);
      for(let j=0;j<count;j++){
        const u=w*((j+.5)/count-.5);
        origin.set(u,.063+.012*clay(),0).applyQuaternion(q).add(p);
        if(cap)size.set(verge?.364:.302,.266,w/count+.016);
        else size.set(w/count*.91,.192,.448);
        const tone=color.set(clay()>.77?0xb95032:0xb46142).multiplyScalar(.75+clay()*.43);
        tiles.matrix(piece.compose(origin,turn,size),tone);
      }
      trim.setColorAt(i,color.set(0x98452e));
    }
    if(w<1.64)continue;
    if(Math.abs(scale.y-.52)<.006&&p.y<.29){
      // Individual foundation courses, with a dark damp line and inset joints.
      trim.setColorAt(i,color.set(0x78634e));
      const count=Math.ceil(w/.922);
      for(let j=0;j<count;j++){
        const u=w*((j+.5)/count-.5);
        dressing.add(x+nz*u+nx*.044,.255,z-nx*u+nz*.044,w/count-.013,.497,.118,
          white.clone().multiplyScalar(.56+rand()*.34),yaw);
      }
      dressing.add(x+.055*nx,.523,z+.055*nz,w,.049,.136,0xc9b18f,yaw);
      dressing.add(x+.056*nx,.062,z+.056*nz,w,.12,.115,0x94856e,yaw);
    }
    if(Math.abs(scale.y-.2)>.004||Math.abs(scale.z-.2)>.004||p.y<4.2)continue;
    const h=p.y;
    // Deep eaves with a shadow bead and paired corbels.
    dressing.add(x+.075*nx,h+.091,z+.075*nz,w+.039,.123,.325,0xd2b997,yaw);
    dressing.add(x+.059*nx,h-.13,z+.059*nz,w,.069,.168,0x9e7455,yaw);
    const mod=Math.round(w/.61);
    for(let j=0;j<mod;j++){
      const a=w*((j+.5)/mod-.5);
      dressing.add(x+nz*a+nx*.057,h-.228,z-nx*a+nz*.057,.146,.185,.179,cream,yaw);
    }
    const end=-w/2+.162;
    if(w>3.9){
      const inset=.121;
      const a=x+nz*end+nx*inset,b=z-nx*end+nz*inset;
      const patina=rand()>.5?0x695044:0x426460;
      pipe.add(a,h*.5,b,.106,h,.106,patina);
      for(let y=.35;y<h;y+=2.06)pipe.add(a,y,b,.145,.084,.145,iron);
      pipe.add(a,.64,b,.15,1.23,.15,iron);
    }
    // Alternating lengths give interlocked quoin stones at a corner.
    if(rand()<.6)for(const sign of [1,-1]){
      const n=Math.round((h-.86)/.44);
      for(let j=0;j<n;j++){
        const length=(j%2?.326:.515),u=sign*(w-length)/2;
        dressing.add(x+nz*u-.009*nx,.565+(j+.5)*(h-.86)/n,z-nx*u-.009*nz,
          length,(h-.86)/n-.013,.103,j%2?0xd4b99a:0xe7ceab,yaw);
      }
    }
  }

  function window(pos:T.Vector3,w:number,h:number,yaw:number,retail:boolean,deep=false,shop=false){
    const nx=Math.sin(yaw),nz=Math.cos(yaw),cos=nz,sin=nx;
    const {x,y,z}=pos;
    const style=Math.floor(791*Math.abs(Math.sin(Math.round((x*nx+z*nz)*8))));
    const inset=retail?.16:.056,ground=y<1.84;
    const frame=[0xe4cca3,0x8b6d46,0x596461,0xc5baa5,0xc5a47e][style%5];
    function put(batch:Batch,u:number,v:number,d:number,a:number,b:number,c:number,t:T.ColorRepresentation,roll=0){
      batch.add(x+cos*u+sin*d,y+v,z-sin*u+cos*d,a,b,c,t,yaw,0,roll);
    }
    if(!shop)put(profile,0,0,deep?-.104:.001,w,h,1,retail?0x79583c:frame);
    const outer=retail?w+.34:w+.132;
    put(drop,0,-.054,.014-inset,outer*1.41,(h+.12)*1.33,1,0xffffff);
    if(shop)return; // A full-height timber front frames the display instead.
    if(retail){
      const base=h*.5;
      for(const side of [-1,1]){
        put(dressing,side*(w*.5+.117),-.2,.016,.148,2*(base+.205),.189,cream);
        put(dressing,side*(w*.5+.117),base-.062,.078,.241,.119,.245,0xe1c394);
        put(dressing,side*(w*.5+.117),.22-y,.082,.254,.41,.221,0xb29c82);
        put(hardware,side*w*.238,.397-y,.033,w*.418,.37,.051,0x3d4436);
        put(hardware,side*w*.238,.397-y,.064,w*.354,.296,.027,0x57604e);
        put(hardware,side*.143,-.158,.071,.026,.372,.035,0xb68646);
      }
      put(hardware,0,base,.054,w+.17,.11,.12,0x443934);
      return;
    }
    if(deep){
      for(const side of [-1,1]){
        put(dressing,side*w*.483,0,-.086,.062,h,.104,frame);
        put(dressing,0,side*h*.476,-.086,w,.066,.104,frame);
      }
    }
    const above=h/2;
    for(const side of [-1,1]){
      put(dressing,side*(w/2+.044),0,.001,.083,h+.086,.094,cream);
      if(ground)put(dressing,side*(w/2+.05),-above-.104,.047,.133,.173,.142,0xc5a680);
    }
    put(dressing,0,above+.082,.085,w+.324,.043,.148,0xe6cba1);
    if(ground && style%3!==1){
      // Segmental fanlights, radial muntins and a slightly proud keystone.
      const rw=w+.155,rh=Math.min(.75,Math.max(.46,(y*2-y-above)*1.43));
      put(lunette,0,above+.064,.095,rw,rh*.754,1,0x263534);
      put(arch,0,above+.059,.012,rw,rh,.864,0xe1c5a0);
      for(let k=1;k<6;k++){
        const t=k*Math.PI/6,dx=.498*rw*Math.cos(t),dy=.359*rh*Math.sin(t);
        put(hardware,dx/2,above+.064+dy/2,.113,Math.hypot(dx,dy),.023,.022,0xab916a,Math.atan2(dy,dx));
      }
      put(hardware,0,above+.049,.12,rw+.31,.059,.093,0x624739);
    }
    if(ground || y>10.5 || rand()>(y<5.8?.34:.144))return;
    // Existing balconies already have their own slab and rail.
    if(existing.some(v=>Math.abs(x-v.x)<.9&&Math.abs(z-v.z)<.9&&Math.abs(y-v.y)<2))return;
    const bw=w+ .67,low=-above-.19;
    put(dressing,0,low,.367,bw+.136,.148,.885,0xd6bb92);
    put(dressing,0,low-.104,.36,bw+.033,.089,.816,0xa17d5f);
    put(balcony,0,low+.09,.725,bw,1,1,iron);
    put(hardware,0,low+.979,.725,bw+.07,.042,.079,0x815334);
    for(const side of [-1,1]){
      put(hardware,side*bw*.497,low+.957,.369,.038,.058,.711,iron);
      for(let j=1;j<=3;j++)put(hardware,side*bw*.497,low+.494,.166*j,.027,.848,.027,iron);
      put(dressing,side*bw*.327,low-.248,.195,.175,.24,.547,0xb99672);
      put(dressing,side*bw*.327,low-.437,.097,.142,.203,.308,0xd1b18e);
    }
  }
  function finish(){
    tiles.finish(parent,"Joinery · terracotta",false);
    dressing.finish(parent,"Joinery · calcarenite");
    profile.finish(parent,"Joinery · window sash");
    pipe.finish(parent,"Copper drains");
    hardware.finish(parent,"Joinery · hardware");
    arch.finish(parent,"Joinery · voussoirs");
    lunette.finish(parent,"Joinery · fanlights",false);
    balcony.finish(parent,"Gallery · wrought iron");
    drop.finish(parent,"Joinery · ambient shade",false,false).renderOrder=1;
  }
  return {window,finish};
}
