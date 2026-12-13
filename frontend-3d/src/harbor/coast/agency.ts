import * as T from "three";
import type { HarborMap } from "../types";
import { Batch, canvas, painted, random, surface } from "./shared";
import { lettering } from "./enamel";
import { piazzaSites } from "./sites";

const teal=0x174447,edge=0x103138,sea=0x27645e,ivory=0xf2d5a5,gold=0xce9852,ink=0x1c2828;
const oak=0x99633e,mahogany=0x6d3622;
type Box = (x:number,y:number,z:number,w:number,h:number,d:number,color:number,yaw?:number,pitch?:number,roll?:number)=>void;

// Four pitches of curved standing-seam copper. Each rib follows the actual roof.
function canopy(group:T.Group, beam:(a:T.Vector3,b:T.Vector3,d:number,color:number)=>void) {
  const steps=7,points:number[]=[],uv:number[]=[],indices:number[]=[];
  const corners=[[-3.69,2.065],[3.69,2.065],[3.69,-2.065],[-3.69,-2.065]];
  const roof=(i:number,t:number)=>{
    const [x,z]=corners[i%4];
    return new T.Vector3(x*(1-.73*t),3.475+.34*t+.78*t*t,z*(1-t));
  };
  for(let i=0;i<4;i++){
    const n=i%2?11:20;
    for(let j=0;j<=steps;j++){
      const t=j/steps;
      const a=roof(i,t),b=roof(i+1,t);
      points.push(...a.toArray(),...b.toArray());
      uv.push(0,t,n/6,t);
      const k=points.length/3-1;
      if(!j)continue;
      indices.push(k-3,k-2,k,k-3,k,k-1);
      for(let l=0;l<n;l++){
        const prev=roof(i,(j-1)/steps).lerp(roof(i+1,(j-1)/steps),l/n);
        beam(prev,a.clone().lerp(b,l/n),l?.034:.066,l?0x537c69:gold);
      }
    }
  }
  const g=new T.BufferGeometry();
  g.setAttribute("position",new T.Float32BufferAttribute(points,3));
  g.setAttribute("uv",new T.Float32BufferAttribute(uv,2));g.setIndex(indices);g.computeVertexNormals();
  const mat=new T.MeshStandardMaterial({color:0x68aa9e,map:surface("yellow_plaster"),side:T.DoubleSide,roughness:.46,metalness:.34});
  const mesh=new T.Mesh(g,mat);mesh.castShadow=mesh.receiveShadow=true;group.add(mesh);
  beam(roof(0,1),roof(1,1),.12,edge);
}

function interior(box:Box,trim:Box){
  const rng=random(215),palette=[0xbb5c45,0xc69552,0x2d5f5c,0x8c382b,0xc8ad80,0x3f4c62];
  box(0,1.57,-1.46,6.18,2.96,.14,teal);
  for(let i=-5;i<=5;i++){
    const x=i*.537;
    box(x,1.584,-1.557,.494,2.628,.084,sea);
    box(x,1.584,-1.606,.42,2.517,.034,teal);
  }
  for(const y of [.279,.984,2.81])box(0,y,-1.62,6.124,.079,.11,ivory);
  box(0,1.74,-1.32,4.1,2.42,.2,0x281e1a);
  for(let j=0;j<=4;j++){
    const y=.78+j*.487;
    box(0,y,-1.05,4.32,.063,.54,mahogany);
    trim(0,y,-.768,4.3,.021,.031,gold);
    if(j===4)break;
    for(let i=0;i<6;i++){
      const x=(i-2.5)*.685;
      if((j+i)%3===1){
        for(const h of [.121,.328]){
          box(x,y+h,-.97,.63,.186,.358,oak);
          trim(x,y+h,-.782,.155,.072,.022,gold);
          trim(x,y+h,-.762,.101,.036,.022,ink);
        }
      }else for(let k=0;k<7;k++){
        const h=.28+.148*rng(),u=x+(k-3)*.086;
        box(u,y+.035+h/2,-1,.079,h,.3,palette[Math.floor(rng()*6)]);
        trim(u,y+h-.045,-.846,.073,.016,.012,gold);
      }
    }
  }
  for(let i=-3;i<=3;i++)box(i*.685,1.76,-1.036,.042,2.05,.51,mahogany);
  for(const s of [-1,1]){
    box(s*3.05,1.62,0,.14,3.1,3.05,teal);
    box(s*2.27,1.69,1.427,1.57,2.74,.145,teal);
    for(let i=-3;i<=3;i++)box(s*2.31+i*.211,.6,1.505,.201,.575,.063,sea);
    for(const y of [.945,1.07,2.62,2.765])box(s*2.303,y,1.564,1.497,.07,.176,oak);
    for(const y of [1.105,2.59])trim(s*2.304,y,1.632,1.32,.042,.072,gold);
    for(const x of [-.629,.629])trim(s*2.304+x,1.85,1.625,.047,1.54,.078,gold);
    box(s*2.304,1.85,1.56,1.24,1.484,.173,mahogany);
    // Raised wood panels and muntins on the two return walls.
    for(let i=-2;i<=2;i++){
      box(s*3.122,1.89,i*.539,.035,1.51,.502,0x223537);
      for(const y of [1.18,1.46,2.25,2.61])trim(s*3.15,y,i*.539,.035,.038,.54,gold);
      box(s*3.149,.675,i*.539,.078,.56,.48,sea);
    }
    for(const dz of [-1.31,-.864,-.433,.433,.864,1.31]){
      box(s*3.163,1.896,dz,.055,1.513,.047,sea);
      trim(s*3.194,1.896,dz,.01,1.458,.011,gold);
    }
    for(const dz of [-.445,.445]){
      trim(s*3.199,1.851,dz,.044,1.17,.032,gold);
      trim(s*3.199,1.851+Math.sign(dz)*.568,0,.044,.034,.885,gold);
    }
    for(const y of [.297,1.036,2.742])box(s*3.102,y,0,.17,.093,3.05,ivory);
  }
  box(0,.602,1.292,3.06,.848,.365,edge);
  for(let i=-2;i<=2;i++){
    box(i*.564,.622,1.476,.524,.591,.058,sea);
    box(i*.564,.622,1.508,.441,.496,.021,teal);
    trim(i*.564,.622,1.529,.25,.027,.023,gold);
  }
  box(0,1.045,1.3,3.215,.114,.904,oak);
  trim(0,1,1.74,3.236,.042,.048,gold);
  // Parcels and letters share the counter with the Blender desk set.
  for(let i=0;i<2;i++){
    const x=.96-i*.28,y=1.224+i*.215;
    box(x,y,1.26,.49,.213,.423,0xbc8952);
    trim(x,y,1.26,.029,.22,.432,ivory);
    trim(x,y,1.26,.493,.22,.025,ivory);
  }
  // A flat bundle supports the overhang of the parcel tied above it.
  box(.557,1.219,1.26,.297,.229,.386,0x8e5130);
  for(let i=0;i<3;i++)box(.557,1.148+i*.071,1.456,.31,.048,.012,i===1?0xd6b780:0xf6daa3);
  trim(.549,1.217,1.259,.016,.234,.416,0x29645e);
  for(let i=0;i<8;i++)box(-.254,1.107+i*.006,1.33,.31,.006,.22,0xf2daae,.47*rng());
  box(0,2.934,0,6.29,.18,3.24,edge);
  for(let i=-5;i<=5;i++){
    box(i*.27,2.678,1.47,.246,.299,.095,0xb77c49);
    box(i*.27,2.69,1.534,.2,.21,.03,i%2?0x94ad92:0xcdb06d);
  }
}

export function agency(town:T.Group,map:HarborMap) {
  const {office}=piazzaSites(map);
  const station=new T.Group();station.name=map.landmarks.agency.name;
  station.position.set(office.x,0,office.z);station.rotation.y=office.yaw;
  town.add(station);
  const paint=new T.MeshStandardMaterial({map:surface("wood_planks"),normalMap:surface("wood_planks",true),
    normalScale:new T.Vector2(.168,.168),roughness:.61});
  paint.onBeforeCompile=s=>{
    s.vertexShader="varying vec3 vBooth;\n"+s.vertexShader.replace("#include <begin_vertex>",`
      #include <begin_vertex>
      vBooth=(instanceMatrix*vec4(position,1.)).xyz;
    `);
    s.fragmentShader="varying vec3 vBooth;\n"+s.fragmentShader.replace("#include <map_fragment>",`
      float grain=texture2D(map,vMapUv).r;
      float under=(1.-smoothstep(-1.2,1.64,vBooth.z))*smoothstep(-1.64,-1.32,vBooth.z);
      float foot=1.-smoothstep(.16,.59,vBooth.y);
      float ledge=1.-smoothstep(0.,.18,abs(vBooth.y-1.));
      float room=1.-smoothstep(.2,1.4,abs(vBooth.x));
      float occlusion=1.-.46*under-.41*foot-.23*ledge;
      occlusion+=smoothstep(3.1,3.22,abs(vBooth.x))*.48;
      diffuseColor.rgb*=max(.24,occlusion)*(.49+grain*1.19);
      float oak=texture2D(map,vBooth.xz*vec2(.69,1.54)).g;
      if(vBooth.y>1.098&&vBooth.y<1.106 && room>.0){
        vec2 uv=vBooth.xz-vec2(-.73,1.35);
        float shadow=1.-smoothstep(.12,.31,length(uv*vec2(.74,.97)));
        shadow+=1.-smoothstep(.102,.235,distance(vBooth.xz,vec2(.284,1.475)));
        shadow+=1.-smoothstep(.165,.42,distance(vBooth.xz,vec2(.94,1.26)));
        diffuseColor.rgb*=mix(1.,.56+.85*oak,room)*(1.-.67*shadow);
      }
    `);
  };
  const copper=new T.MeshStandardMaterial({metalness:.62,roughness:.36});
  const timber=new Batch(new T.BoxGeometry(),paint);
  const border=new Batch(new T.BoxGeometry(),copper);
  const cylinders=new Batch(new T.CylinderGeometry(.5,.5,1,16),copper);
  const bulb=new Batch(new T.SphereGeometry(.5,14,10),new T.MeshStandardMaterial({
    roughness:.27,emissive:0xffb957,emissiveIntensity:1.8}));
  const paving=new Batch(new T.BoxGeometry(),new T.MeshStandardMaterial({
    roughness:.8,map:surface("yellow_plaster")}));
  const box=timber.add.bind(timber),trim=border.add.bind(border),tube=cylinders.add.bind(cylinders);
  function beam(a:T.Vector3,b:T.Vector3,d:number,color:number){
    const dir=b.clone().sub(a);
    const length=dir.length();
    const q=new T.Quaternion().setFromUnitVectors(T.Object3D.DEFAULT_UP,dir.normalize());
    cylinders.matrix(new T.Matrix4().compose(a.clone().lerp(b,.5),q,new T.Vector3(d,length+.009,d)),color);
  }
  for(let i=-5;i<=5;i++){
    paving.add(i*.664,.036,.317,.659,.133,4.33,0xfff5e0);
    paving.add(i*.611,.148,.183,.607,.108,3.61,0xfff9ed);
  }
  interior(box,trim);
  // The approach from the fountain sees the post office's other entrance.
  // Recessed collection boxes flank the municipal post board.
  box(0,1.88,-1.686,2.42,1.39,.112,edge);
  for(const sign of [-1,1]){
    const x=2.148*sign;
    for(const y of [1.238,2.522])trim(0,y,-1.756,2.38,.038,.05,gold);
    trim(sign*1.172,1.88,-1.756,.038,1.327,.05,gold);
    box(x,1.48,-1.702,.814,1.18,.202,0x902f26);
    for(const y of [.896,1.24,1.975,2.104])trim(x,y,-1.712,.863,.039,.262,gold);
    box(x,1.663,-1.812,.632,.104,.024,ink);
    trim(x,1.741,-1.85,.68,.051,.171,gold,0,-.24);
    box(x,1.412,-1.808,.477,.177,.024,ivory);
    for(const k of [-1,0,1])box(x,1.412+k*.034,-1.824,.311,.01,.014,ink);
    tube(x,1.093,-1.824,.056,.069,.056,gold,0,Math.PI/2);
    box(x,2.583,-1.827,.093,.08,.399,ink);
    bulb.add(x,2.424,-1.984,.18,.256,.18,0xffcc8d);
    for(const y of [2.555,2.304])tube(x,y,-1.984,.221,.052,.221,ink);
  }
  const board=canvas(1024,512);
  board.fillStyle="#f5ddac";board.fillRect(0,0,1024,512);
  board.lineWidth=4;board.strokeStyle="#935332";board.strokeRect(15,15,994,482);
  board.textAlign="center";board.fillStyle="#15504b";
  board.font="bold 85px Georgia";board.letterSpacing="12px";board.fillText("POSTE",512,126);
  board.font="bold 34px Georgia";board.letterSpacing="6px";board.fillText("P O R T O   •   L E V A N T E",512,190);
  for(let i=0;i<2;i++){
    const x=260+i*504;
    board.fillStyle=i?"#215557":"#9c4934";board.fillRect(x-212,234,424,204);
    board.font="bold 48px Georgia";board.fillStyle="#fff1cd";board.fillText(i?"MARE":"TERRA",x,313);
    board.font="bold 40px 'Microsoft YaHei'";board.fillText(i?map.landmarks.pier.name:map.landmarks.fountain.name,x,391,360);
  }
  const plaque=new T.Mesh(new T.PlaneGeometry(2.29,1.228),new T.MeshStandardMaterial({map:painted(board),roughness:.68}));
  plaque.rotation.y=Math.PI;plaque.position.set(0,1.88,-1.748);station.add(plaque);
  for(const s of [-1,1]){
    for(const x of [1.54,3.065]){
      const u=x*s;
      box(u,1.698,1.519,.168,2.94,.214,teal);
      trim(u,1.747,1.626,.058,2.64,.018,gold);
      for(const [y,w,h,col] of [[.285,.32,.155,edge],[.454,.264,.189,ivory],[.553,.28,.037,gold],
          [1.056,.245,.102,oak],[2.536,.245,.07,ivory],[2.676,.285,.146,teal],[2.769,.34,.046,gold],[2.84,.371,.087,ivory]]){
        box(u,y,1.537,w,h,w,col);
      }
    }
    for(const z of [-1.52,1.54])box(3.068*s,1.714,z,.19,3.03,.184,teal);
    for(let i=0;i<4;i++)box(3.077*s,2.854,-1.04+i*.717,.86,.065,.134,ivory,0,0,.45*s);
    for(const u of [1.533,3.065])box(s*u,2.773,1.792,.099,.097,.719,oak,0,-.456);
    // Bracketed hexagonal lanterns and warm milk-glass globes.
    const u=2.831*s;
    trim(u,2.948,1.789,.06,.054,.66,ink);
    tube(u,2.812,2.028,.035,.343,.035,gold);
    for(const [y,w] of [[2.696,.115],[2.661,.174],[2.617,.256],[2.578,.303],[2.219,.214],[2.184,.141],[2.143,.064]]){
      tube(u,y,2.028,w,.046,w,y===2.578?gold:ink);
    }
    bulb.add(u,2.406,2.028,.247,.411,.247,0xffcf72);
    for(let i=0;i<4;i++){
      const a=i*Math.PI/2+.78;
      tube(u+Math.cos(a)*.13,2.409,2.028+Math.sin(a)*.13,.019,.354,.019,ink);
    }
    for(let i=0;i<2;i++)box(1.5*s,2.204+i*.108,1.5,.114,.104,.61,ivory,0,.47);
  }
  for(const [y,w,h,d,col] of [[.24,6.37,.105,3.28,edge],[2.944,6.91,.136,3.724,ivory],[3.136,7,.32,3.798,teal],
    [3.317,7.21,.068,3.92,gold],[3.372,7.39,.084,4.056,edge],[3.451,7.444,.09,4.196,sea]]){
    box(0,y,0,w,h,d,col);
  }
  for(const side of [-1,1])for(let i=-14;i<=14;i++)
    box(i*.233,3.016,1.898*side,.095,.152,.108,ivory);
  canopy(station,beam);
  // Gilded fascia, circular clock and a roof fitting for the existing bunting.
  box(0,3.355,1.982,4.069,.866,.235,edge);
  for(const y of [2.962,3.766])trim(0,y,2.008,4.134,.047,.252,gold);
  for(const s of [-1,1]){
    trim(s*2.023,3.37,2.037,.042,.827,.176,gold);
    box(.68*s,3.956,1.853,1.53,.124,.257,edge,0,0,-.312*s);
    trim(.684*s,4.026,1.889,1.625,.047,.286,gold,0,0,-.312*s);
  }
  for(const [z,d,h,col] of [[1.705,1.083,.368,teal],[1.892,1.023,.107,gold],[1.941,.914,.11,edge],[1.993,.784,.055,gold]])
    tube(0,4.273,z,d,h,d,col,0,Math.PI/2);
  tube(.17,5.306,1.95,.052,1.426,.052,gold);
  tube(.17,4.827,1.95,.105,.176,.105,edge);
  const updateClock=lettering(station,map);
  timber.finish(station,"Bottega · painted joinery");
  border.finish(station,"Bottega · brass fillets");
  cylinders.finish(station,"Bottega · copper fittings");
  paving.finish(station,"Bottega · stone");
  bulb.finish(station,"Bottega · glass",false);
  return updateClock;
}
