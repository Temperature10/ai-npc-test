import * as T from "three";
import type { HarborMap } from "../types";
import { archedGlass } from "./rooms";
import { canvas,painted,surface } from "./shared";

// A dedicated mesh replaces only the relevant elevation. The side walls,
// shared roof, clock hands, collision footprint and entrance points stay put.
const fronts=[
  {id:"200437576",edge:13,asset:"SalaDelMare",width:7.82,cut:3.065,height:9,
    name:"SALA  DEL  MARE",y:3.568,out:.285,labelWidth:4.78},
  {id:"200437556",edge:0,asset:"Locanda",width:10.35,cut:0,height:10,
    name:"LOCANDA  DEL  SOLE",y:3.49,out:.353,labelWidth:3.41}
] as const;

export function limestone(){
  const mat=new T.MeshStandardMaterial({
    map:surface("rough_plaster_03"),vertexColors:true,roughness:.78,side:T.DoubleSide,
    envMapIntensity:1.18
  });
  mat.onBeforeCompile=s=>{
    s.vertexShader="varying vec3 stonePos; varying float fitting;\n"+s.vertexShader.replace("#include <uv_vertex>",`
      #include <uv_vertex>
      stonePos=position;
      fitting=uv.x;
    `);
    s.fragmentShader="varying vec3 stonePos; varying float fitting;\n"+s.fragmentShader
      .replace("#include <map_fragment>",`
        vec2 m=stonePos.xy+stonePos.z*vec2(.572,.341);
        float grain=texture2D(map,m*.34).r;
        float stain=texture2D(map,m*vec2(.44,.082)).g;
        float tide=1.-smoothstep(.24,1.24,stonePos.y+stain*.25);
        vec3 patina=mix(vec3(.98,.97,.91),vec3(.63,.69,.71),tide);
        diffuseColor.rgb*=mix(patina*clamp(.48+grain*.92+.41*stain,.53,1.3),vec3(1.),fitting);
      `)
      .replace("#include <roughnessmap_fragment>",`
        #include <roughnessmap_fragment>
        roughnessFactor=mix(.78,.19,smoothstep(.025,.33,fitting));
      `)
      .replace("#include <metalnessmap_fragment>",`
        #include <metalnessmap_fragment>
        metalnessFactor=fitting;
      `);
  };
  return mat;
}
function inscription(title:string,span:number){
  const ctx=canvas(1536,128);
  ctx.textAlign="center";ctx.font="bold 96px Georgia,serif";ctx.letterSpacing="13px";
  ctx.fillStyle="#ffde91";ctx.fillText(title,768,97,1250);
  for(const x of [57,1479]){
    ctx.save();ctx.translate(x,62);
    for(let i=0;i<8;i++){
      ctx.rotate(Math.PI/4);ctx.beginPath();ctx.moveTo(-9,0);ctx.lineTo(0,i%2?29:43);ctx.lineTo(9,0);ctx.fill();
    }
    ctx.restore();
  }
  const face=new T.Mesh(new T.PlaneGeometry(span,span/13.7),new T.MeshLambertMaterial({
    map:painted(ctx),alphaTest:.38,emissive:0x512f09,emissiveIntensity:.57,side:T.FrontSide
  }));
  face.receiveShadow=true;
  return face;
}

export function installFronts(town:T.Group,group:T.Group,map:HarborMap,assets:T.Object3D){
  const wall=group.getObjectByName("wall") as T.Mesh;
  const p=wall.geometry.attributes.position;
  const hidden=new Set<number>();
  const m=new T.Matrix4(),col=new T.Color();
  const material=limestone();
  for(const spec of fronts){
    const house=map.buildings.find(b=>b.id===spec.id);
    const template=assets.getObjectByName(spec.asset);
    if(!house||!house.footprint[spec.edge+1]||!(template instanceof T.Mesh))continue;
    const [x,z]=house.footprint[spec.edge],[u,v]=house.footprint[spec.edge+1];
    const width=Math.hypot(u-x,v-z);
    if(Math.abs(width-spec.width)>.18||house.h!==spec.height)continue;
    const cx=(x+u)*.5,cz=(z+v)*.5,nx=(v-z)/width,nz=(x-u)/width;
    const yaw=Math.atan2(nx,nz);
    const model=new T.Mesh(template.geometry.clone(),material);
    model.castShadow=model.receiveShadow=true;
    model.position.set(cx,0,cz);model.rotation.y=yaw;model.scale.x=width/spec.width;
    model.name=spec.asset;
    town.add(model);
    model.add(archedGlass(spec.asset==="SalaDelMare"));
    const title=inscription(spec.name,spec.labelWidth);
    title.position.set(0,spec.y,spec.out);model.add(title);
    const depth=(x:number,z:number)=>(x-cx)*nx+(z-cz)*nz;
    const along=(x:number,z:number)=>Math.abs((x-cx)*nz-(z-cz)*nx);
    if(spec.cut===0){
      // Push the original coplanar pair back behind the three deep archways.
      // Do not touch party walls, end gables or the building footprint.
      for(let i=0;i<p.count;i+=3){
        if([i,i+1,i+2].every(j=>Math.abs(depth(p.getX(j),p.getZ(j)))<.002
            &&along(p.getX(j),p.getZ(j))<=width*.5+.003&&p.getY(j)<=house.h+.001)){
          for(let j=i;j<i+3;j++)p.setXYZ(j,p.getX(j)-nx*.452,p.getY(j),p.getZ(j)-nz*.452);
        }
      }
    }
    for(const name of ["pane","trim","shutter","crimson","awning"]){
      const mesh=group.getObjectByName(name) as T.InstancedMesh;
      if(!mesh)continue;
      let slot=0;
      for(let i=0;i<mesh.count;i++){
        mesh.getMatrixAt(i,m);
        const e=m.elements,x=e[12],z=e[14],y=e[13];
        const normal=e[8]*nx+e[10]*nz;
        const match=y>=spec.cut&&y<=house.h+.041&&Math.abs(depth(x,z)-.545)<.61&&
          along(x,z)<width*.5+.041&&normal>.93*Math.hypot(e[8],e[10]);
        if(match){
          if(name==="pane")hidden.add(i);
          continue;
        }
        // Pane numbers select each shop's stock. Preserve the original IDs.
        if(name!=="pane"&&slot!==i){
          mesh.setMatrixAt(slot,m);
          if(mesh.instanceColor){mesh.getColorAt(i,col);mesh.setColorAt(slot,col)}
        }
        slot++;
      }
      if(name!=="pane")mesh.count=slot;
    }
  }
  return hidden;
}
