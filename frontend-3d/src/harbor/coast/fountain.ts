import * as T from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import type { HarborMap } from "../types";
import { Batch, canvas, painted, random, surface } from "./shared";
import { piazzaSites } from "./sites";
import { runningWater } from "./jets";
import type { RainMirror } from "./rain";

const tau=Math.PI*2;

// A continuous turned profile with split edges at the mouldings. Horizontal
// texture density follows circumference, not the number of segments.
function turned(profile:number[][],tint:number,flutes=0) {
  const geo=new T.LatheGeometry(profile.map(([r,y])=>new T.Vector2(r,y)),144);
  const p=geo.attributes.position, uv=geo.attributes.uv;
  const stone=new T.Color(tint), colors:number[]=[];
  let line=0;
  const run=profile.map(([r,y],i)=>{
    if(i)line+=Math.hypot(r-profile[i-1][0],y-profile[i-1][1]);
    return line;
  });
  const repeat=Math.ceil(tau*Math.max(...profile.map(([r])=>r))/1.77);
  for(let i=0;i<p.count;i++) {
    const j=i%profile.length, u=uv.getX(i), r=profile[j][0];
    const cut=flutes ? .025*(.5+.5*Math.cos(tau*u*flutes))**2 : 0;
    p.setXYZ(i,p.getX(i)*(1+cut),p.getY(i),p.getZ(i)*(1+cut));
    uv.setXY(i,u*repeat,run[j]/1.7);
    const light=(profile[j][2]??1)*(.92+cut*3);
    colors.push(stone.r*light,stone.g*light,stone.b*light);
    if(!r)uv.setX(i,0);
  }
  if(flutes)geo.computeVertexNormals();
  geo.setAttribute("color",new T.Float32BufferAttribute(colors,3));
  return geo;
}

// Carved, gently twisting starfish with five rows of raised gilded bosses.
function starfish(bronze:T.Material,studs:Batch) {
  const positions:number[]=[],colors:number[]=[],indices:number[]=[];
  const steps=130,bands=11;
  const at=(a:number,t:number,side:number)=>{
    const lobe=(.5+.5*Math.cos(5*a))**3.6;
    const r=(.285+.49*lobe)*t,theta=a+.155*t*t;
    const depth=.178*Math.sqrt(1-t**1.68)*(1+.13*lobe)+.007;
    return new T.Vector3(Math.sin(theta)*r,2.92+Math.cos(theta)*r,side*depth+.05*t*Math.sin(3*a));
  };
  for(const side of [-1,1]){
    for(let i=0;i<=steps;i++){
      const a=tau*i/steps;
      for(let j=0;j<=bands;j++){
        const t=j/bands,v=at(a,t,side);
        positions.push(v.x,v.y,v.z);
        const patina=(.5-.5*Math.cos(5*a))*(.9-.5*t)*t;
        const col=new T.Color(0xe3a658).lerp(new T.Color(0x24766d),patina*1.4);
        colors.push(col.r,col.g,col.b);
        if(i&&j){
          const b=positions.length/3-1,c=b-bands-1;
          indices.push(c-1,b-1,b,c-1,b,c);
        }
      }
    }
    for(let i=0;i<5;i++)for(let j=1;j<=9;j++){
      const t=j/10,v=at(i*tau/5,t,side),d=.061-.036*t;
      studs.add(v.x,v.y,v.z,d,d,d,0xffcf70);
    }
  }
  const g=new T.BufferGeometry();
  g.setAttribute("position",new T.Float32BufferAttribute(positions,3));
  g.setAttribute("color",new T.Float32BufferAttribute(colors,3));
  g.setIndex(indices);g.computeVertexNormals();
  return new T.Mesh(g,bronze);
}

function mosaic(){
  const ctx=canvas(768,128),rand=random(786);
  ctx.fillStyle="#aa986e";ctx.fillRect(0,0,768,128);
  for(let j=0;j<8;j++)for(let i=0;i<48;i++){
    const line=Math.round(3.5+1.42*Math.sin(i*Math.PI/8));
    const age=.8+.2*rand();
    ctx.fillStyle=j===0||j===7?"#deb678":j===line?"#fecb7c":j===line+1?"#b4ded0":
      ["#185961","#157573","#126463","#268480"][Math.floor(rand()*4)];
    ctx.globalAlpha=age;
    ctx.fillRect(16*i+.7,16*j+.9,14.9,14.56);
  }
  const tile=painted(ctx);tile.wrapS=T.RepeatWrapping;tile.repeat.x=14;
  return tile;
}

export function fountain(town:T.Group,map:HarborMap,mirror:RainMirror) {
  const {pool}=piazzaSites(map);
  const fountain=new T.Group();
  fountain.name="Fontana · Stella Marina";
  fountain.position.set(pool.x,0,pool.z);
  fountain.rotation.y=2.22;
  town.add(fountain);
  const stone=new T.MeshStandardMaterial({vertexColors:true,roughness:.7,side:T.DoubleSide,
    map:surface("rough_plaster_03"),normalMap:surface("yellow_plaster",true),normalScale:new T.Vector2(.48,.48)});
  stone.onBeforeCompile=s=>{
    s.vertexShader="varying vec3 fontana;\n"+s.vertexShader.replace("#include <begin_vertex>", "#include <begin_vertex>\nfontana=position;");
    s.fragmentShader="varying vec3 fontana;\n"+s.fragmentShader.replace("#include <map_fragment>",`
      vec3 rock=texture2D(map,vMapUv).rgb;
      float r=length(fontana.xz);
      float a=atan(fontana.x,fontana.z);
      float marks=smoothstep(.1,.73,sin(a*22.)+.41*sin(a*68.));
      float edge=1.-smoothstep(.64,.83,fontana.y+.047*rock.g);
      float drench=r<1.26?.83+.125*marks:edge*(1.-smoothstep(2.46,2.75,r))+.26*marks;
      diffuseColor.rgb*=(.23+.78*rock)*mix(vec3(1.),vec3(.51,.61,.68),drench);
    `).replace("#include <roughnessmap_fragment>",`
      #include <roughnessmap_fragment>
      roughnessFactor=mix(.69,.27,drench);
    `);
  };
  const metal=new T.MeshStandardMaterial({metalness:.72,roughness:.34,side:T.DoubleSide,vertexColors:true});
  const stonework=[
    turned([[2.882,-.03,.43],[2.882,.07,.7],[2.844,.12],[2.77,.12],[2.74,.15],[2.73,.2],
      [2.64,.24,.56],[2.63,.53,.65],[2.7,.56,.64],[2.74,.61],[2.7,.64],[2.76,.66],
      [2.78,.715],[2.765,.756],[2.724,.773],[2.48,.773],[2.443,.752],[2.435,.709,.6],[2.428,.34,.32]],0xffebca),
    turned([[.83,.41,.42],[.83,.733,.46],[.78,.81],[.64,.86,.75],[.6,.9],[.62,.951],[.49,.98],
      [.47,1.15,.67],[.54,1.2],[.54,1.26,.59],[.8,1.34],[1,1.46],[1.087,1.6],[1.08,1.62],[.77,1.65]],0xf4e4ca,24),
    turned([[1.06,1.568],[1.15,1.605],[1.172,1.648],[1.16,1.7],[1.104,1.734],[.98,1.73],[.94,1.56]],0xffeacb),
  ];
  const castings=[
    turned([[.37,1.6],[.35,1.78],[.3,1.826],[.29,1.85],[.23,1.93],[.22,2.09],[.31,2.142],
      [.32,2.194],[.29,2.23],[.132,2.29],[.11,2.79]],0x427868,16),
    turned([[.29,1.78],[.37,1.815],[.363,1.86],[.26,1.894]],0xc78f4e),
    turned([[.22,2.094],[.31,2.12],[.33,2.17],[.285,2.18]],0xf6be68),
    turned([[.575,.917],[.647,.94],[.646,.975],[.56,.987]],0x568575),
  ];
  for(const [parts,material] of [[stonework,stone],[castings,metal]] as const){
    const mesh=new T.Mesh(mergeGeometries(parts),material);
    mesh.castShadow=mesh.receiveShadow=true;
    fountain.add(mesh);parts.forEach(p=>p.dispose());
  }
  const frieze=new T.Mesh(new T.CylinderGeometry(2.647,2.647,.25,144,1,true),
    new T.MeshStandardMaterial({map:mosaic(),roughness:.26}));
  frieze.position.y=.389;frieze.receiveShadow=true;fountain.add(frieze);
  const fittings=new Batch(new T.CylinderGeometry(.5,.55,1,16),new T.MeshStandardMaterial({metalness:.64,roughness:.32}));
  const studs=new Batch(new T.SphereGeometry(.5,8,6),new T.MeshStandardMaterial({metalness:.58,roughness:.29}));
  const star=starfish(metal,studs);
  star.castShadow=star.receiveShadow=true;fountain.add(star);
  for(let i=0;i<8;i++){
    const a=i*tau/8;
    for(const [r,y,d,length,c] of [[.34,1.897,.155,.21,0x35655d],[.438,1.965,.128,.17,0xb28849],[.48,1.998,.155,.046,0xe5b363]]){
      fittings.add(Math.sin(a)*r,y,Math.cos(a)*r,d,length,d,c,a,.88);
    }
    fittings.add(Math.sin(a)*.503,2.018,Math.cos(a)*.503,.103,.027,.103,0x163231,a,.88);
    for(const [r,d,c] of [[2.65,.244,0x183b35],[2.682,.192,0xc49858],[2.712,.126,0x37726e]]){
      studs.add(r*Math.sin(a),.39,r*Math.cos(a),d,d,.081,c,a);
    }
  }
  studs.finish(fountain,"Starfish · repoussé");fittings.finish(fountain,"Spouts");
  return runningWater(fountain,mirror);
}
