import * as T from 'three';

// World-space metres. The grid and nominal landmark coordinates never change.
// Group repeated shapes across the entire waterfront, including railings and rigging.
const TAU = Math.PI * 2;
const CREAM = 0xffefcb, CORAL = 0xda543e, TEAL = 0x187671, BRASS = 0xe9ab4c;
const WOOD = 0xac6441, OAK = 0xde9960, DARK = 0x21474a, GLASS = 0x89d2d0;
const SALT = 0xfffbef, STONE = 0xdcb790, CLAY = 0xbb5738;
const canvas = n => {
  const el = document.createElement('canvas');
  el.width = el.height = n;
  return el.getContext('2d');
};

// Repeating natural stone. The existing colour map already distinguishes
// warm pavement, grass and sea, so it can also mask the high-frequency detail.
export function plazaMaterial(ground, rand) {
  const ctx = canvas(512);
  ctx.fillStyle = '#a79986';
  ctx.fillRect(0,0,512,512);
  for (let j=0; j<16; j++) for (let i=-1; i<8; i++) {
    const x = i*64 + (j%2)*32, y = j*32;
    const v = 86 + Math.floor(rand()*13);
    ctx.fillStyle = 'hsl(36,23%,'+v+'%)';
    ctx.beginPath(); ctx.roundRect(x+.75,y+.75,62.5,30.5,2+rand()*2); ctx.fill();
    ctx.fillStyle='#fffefaac'; ctx.fillRect(x+3,y+1,58,1.3);
    ctx.fillStyle='#7545352b'; ctx.fillRect(x+3,y+30,58,1);
  }
  for (let i=0;i<24000;i++){
    ctx.fillStyle = i%2?'#82523717':'#ffffff42';
    ctx.fillRect(rand()*512,rand()*512,.8+rand()*3,1.1);
  }
  const tiles = new T.CanvasTexture(ctx.canvas);
  tiles.wrapS = tiles.wrapT = T.RepeatWrapping;
  tiles.anisotropy = 4;
  const mat = new T.MeshStandardMaterial({map:ground,roughness:1});
  mat.onBeforeCompile = shader => {
    shader.uniforms.pavingTiles = {value:tiles};
    shader.fragmentShader = 'uniform sampler2D pavingTiles;\n' + shader.fragmentShader
      .replace('#include <map_fragment>', `
        #include <map_fragment>
        float paved = smoothstep(0.05, 0.20, diffuseColor.r - diffuseColor.b) *
                      smoothstep(-0.03, 0.08, diffuseColor.r - diffuseColor.g);
        vec3 tiles = texture2D(pavingTiles, vMapUv * 86.).rgb;
        diffuseColor.rgb *= mix(vec3(1.), tiles * vec3(1.025,1.035,1.07), paved);
      `);
  };
  mat.addEventListener('dispose',()=>tiles.dispose());
  return mat;
}

function batches(scene) {
  const group = new T.Group();
  group.name = 'Portofino · waterfront';
  const solid = new T.MeshStandardMaterial({roughness:.84});
  const shapes = {
    block:new T.BoxGeometry(),
    post:new T.CylinderGeometry(.5,.5,1,6),
    disc:new T.CylinderGeometry(.5,.5,1,22),
    leaf:new T.IcosahedronGeometry(.50,0),
    fruit:new T.IcosahedronGeometry(.50,1),
    hoop:new T.TorusGeometry(.45,.05,5,20),
    pot:new T.CylinderGeometry(.5,.34,1,14)
  };
  const pools = {}, faceXYZ = [], faceRGB = [];
  const matrix = new T.Matrix4(), q = new T.Quaternion(), yAxis = new T.Vector3(0,1,0);
  const scale = new T.Vector3(), mid = new T.Vector3(), tint = new T.Color();
  const euler = new T.Euler(0,0,0,'YXZ');
  function add(shape,center,rotation,w,h,d,color) {
    const p = pools[shape] ??= {matrices:[], colors:[]};
    matrix.compose(center,rotation,scale.set(w,h,d)).toArray(p.matrices,p.matrices.length);
    tint.set(color).toArray(p.colors,p.colors.length);
  }
  function frame(x,z,yaw=0,k=1) {
    const a = Math.cos(yaw)*k, b = Math.sin(yaw)*k;
    const world = (u,y,v)=>new T.Vector3(x+a*u+b*v,k*y,z-b*u+a*v);
    const part = (shape,u,y,v,w,h,d,color,turn=0,pitch=0,roll=0) =>
      add(shape,world(u,y,v),q.setFromEuler(euler.set(pitch,yaw+turn,roll,'YXZ')),w*k,h*k,d*k,color);
    const box = (...p)=>part('block',...p);
    const disc = (u,y,v,diameter,h,c)=>part('disc',u,y,v,diameter,h,diameter,c);
    const rod = (start,end,diameter,c)=>{
      const p = world(...start), r = world(...end);
      mid.lerpVectors(p,r,.5);
      const delta = r.sub(p), length = delta.length();
      if(length<.0001)return;
      add('post',mid,q.setFromUnitVectors(yAxis,delta.normalize()),diameter*k,length,diameter*k,c);
    };
    function face(c,...points) {
      const vertices = points.map(p=>world(...p));
      tint.set(c);
      for(let i=2; i<vertices.length; i++) {
        for(const v of [vertices[0],vertices[i-1],vertices[i]]){
          v.toArray(faceXYZ,faceXYZ.length);
          tint.toArray(faceRGB,faceRGB.length);
        }
      }
    }
    return {part,disc,box,rod,face};
  }
  function finish(){
    for(const [name,p] of Object.entries(pools)){
      const mesh = new T.InstancedMesh(shapes[name],solid,p.matrices.length/16);
      mesh.name = 'promenade · ' + name;
      mesh.instanceMatrix.array.set(p.matrices);
      mesh.instanceColor = new T.InstancedBufferAttribute(new Float32Array(p.colors),3);
      mesh.castShadow = name !== 'fruit';
      mesh.receiveShadow = true;
      group.add(mesh);
    }
    const geo = new T.BufferGeometry();
    geo.setAttribute('position',new T.Float32BufferAttribute(faceXYZ,3));
    geo.setAttribute('color',new T.Float32BufferAttribute(faceRGB,3));
    geo.computeVertexNormals();
    const sails = new T.Mesh(geo,new T.MeshStandardMaterial({
      roughness:.87,vertexColors:true,side:T.DoubleSide
    }));
    sails.name = 'Striped linen, rigging and hulls';
    sails.castShadow = sails.receiveShadow = true;
    group.add(sails);
    scene.add(group);
  }
  return {frame,finish};
}

function compass(scene,x,z) {
  const ctx = canvas(768);
  ctx.translate(384,384);
  const n = 32;
  const radial = (angle,r)=>[r*Math.cos(angle),r*Math.sin(angle)];
  function circle(radius,w,c){
    ctx.beginPath();ctx.arc(0,0,radius,0,TAU);
    ctx.lineWidth=w;ctx.strokeStyle=c;ctx.stroke();
  }
  function tile(color,...p){
    ctx.fillStyle=color;
    ctx.beginPath();for(const v of p)ctx.lineTo(...v);
    ctx.closePath();ctx.fill();
  }
  const blue='#357b7e', gold='#d08b52', white='#fff2cd', navy='#24505a';
  circle(360,30,blue);circle(380,4,navy);circle(338,7,white);circle(327,8,gold);
  circle(207,9,blue);circle(192,5,navy);
  for(let i=0;i<n;i++){
    const a=i*TAU/n;
    tile(white,radial(a-.055,360),radial(a,372),radial(a+.055,360),radial(a,348));
    if(i%2)continue;
    const r=i%4 ? 219:304;
    tile(i%4?gold:blue,radial(a,r),radial(a-.25,58),[0,0]);
    tile(i%4?white:navy,radial(a,r),radial(a+.25,58),[0,0]);
  }
  circle(25,39,white);circle(41,7,gold);circle(13,26,blue);
  const map = new T.CanvasTexture(ctx.canvas);map.colorSpace=T.SRGBColorSpace;map.anisotropy=4;
  const compass = new T.Mesh(new T.PlaneGeometry(6.2,6.2),
    new T.MeshStandardMaterial({map,alphaTest:.45,roughness:.94}));
  compass.position.set(x,-.018,z);
  compass.rotation.x=-Math.PI/2;
  compass.receiveShadow=true;compass.name='Compass rose';
  scene.add(compass);
}

function bistro({box,part,disc,rod,face},color) {
  // Fabric panels curve over the ribs. Each panel has a scalloped, piped hem.
  const n=12, r=1.64;
  function point(i,t,drop=0){
    const a=i*TAU/n;
    return [Math.cos(a)*r*t,3.02-.47*t*t-.13*t-drop,Math.sin(a)*r*t];
  }
  for(let i=0;i<n;i++){
    const tint=i%2?color:CREAM;
    face(tint,point(0,0),point(i,.42),point(i+1,.42));
    for(const [a,b] of [[.42,.74],[.74,.95],[.95,1]])
      face(a===.95?CREAM:tint,point(i,a),point(i+1,a),point(i+1,b),point(i,b));
    rod([0,2.22,0],point(i,.68,.03),.025,BRASS);
    for(let j=0;j<5;j++){
      const a=i+j/5,b=i+(j+1)/5;
      const edge=t=>.105+.092*Math.sin((t-i)*Math.PI);
      face(tint,point(a,1),point(b,1),point(b,1,edge(b)),point(a,1,edge(a)));
      face(BRASS,point(a,1,edge(a)),point(b,1,edge(b)),point(b,1,edge(b)+.018),point(a,1,edge(a)+.018));
    }
  }
  disc(0,1.50,0,.073,3.1,WOOD);
  disc(0,2.25,0,.115,.12,BRASS);
  part('fruit',0,3.06,0,.15,.18,.15,BRASS);
  disc(0,.037,0,.64,.08,DARK);
  disc(0,.11,0,.26,.1,DARK);
  disc(0,.4,0,.10,.58,DARK);
  disc(0,.738,0,1.34,.092,WOOD);
  disc(0,.782,0,1.35,.043,BRASS);
  disc(0,.81,0,1.30,.035,CREAM);
  for(const s of [-1,1]){
    // Two chairs, turned slats, curved back braces, striped cushions.
    const u=1.06*s;
    for(const t of [-1,1]){
      rod([u-.26,.01,.24*t],[u-.195,.46,.20*t],.052,DARK);
      rod([u+.26,.01,.24*t],[u+.195,.46,.20*t],.052,DARK);
      rod([u+.20*s,.39,.20*t],[u+.29*s,.97,.20*t],.051,WOOD);
    }
    for(let i=0;i<4;i++)box(u,.46,(i-1.5)*.126,.52,.074,.119,i%2?OAK:WOOD);
    for(let i=0;i<3;i++)box(u+(.235+i*.024)*s,.695+i*.12,0,.053,.094,.53,i===1?color:OAK);
    box(u,.515,0,.41,.05,.47,color);
    for(let i=-2;i<=2;i++)box(u,.542,.08*i,.41,.006,.028,CREAM);
    // Espresso cup, saucer and handle.
    disc(.412*s,.842,.092*s,.24,.018,SALT);
    part('pot',.412*s,.904,.092*s,.146,.11,.146,SALT);
    disc(.412*s,.962,.092*s,.118,.006,0x58331e);
    part('hoop',.412*s,.913,.168*s,.098,.098,.11,BRASS,Math.PI/2);
  }
  part('pot',0,.94,-.33,.175,.23,.175,TEAL);
  for(let i=0;i<3;i++){
    rod([0,1,-.33],[(i-1)*.1,1.22-.04*(i%2),-.33],.014,0x4d874a);
    part('fruit',(i-1)*.1,1.225-.04*(i%2),-.33,.118,.10,.11,i%2?0xffcc34:CORAL);
  }
}

function bench({box,rod,part}) {
  for(let i=-2;i<=2;i++)box(0,.48,.117*i,2.22,.057,.104,i%2?WOOD:OAK);
  for(let i=0;i<4;i++)box(0,.65+.134*i,-.25-i*.018,2.22,.116,.049,i%2?WOOD:OAK,0,-.13);
  for(const x of [-.875,.875]){
    for(const s of [-1,1])rod([x,.018,.26*s],[x,.46,.17*s],.078,DARK);
    rod([x,.43,-.26],[x,.43,.24],.073,DARK);
    rod([x,.42,-.26],[x,1.12,-.35],.073,DARK);
    rod([x,.5,.21],[x,.72,.21],.059,DARK);
    box(x,.74,-.02,.095,.049,.57,TEAL);
    for(let i=0;i<4;i++)part('post',x,.656+.134*i,-.218-i*.018,.039,.018,.039,BRASS,0,Math.PI/2);
  }
}

function planter({part,disc,rod},colour,tree=false) {
  part('pot',0,.29,0,.79,.6,.79,CLAY);
  disc(0,.56,0,.85,.11,WOOD);disc(0,.607,0,.82,.044,CREAM);
  disc(0,.633,0,.72,.016,0x5c4036);
  for(let i=0;i<10;i++){
    const a=i*TAU/10;
    part('leaf',.28*Math.sin(a),.76,.28*Math.cos(a),.34,.3,.63,i%2?0x5f9b54:0x428261,a,i%2?.28:-.3);
    part('leaf',.24*Math.sin(a),.93+.08*(i%3),.24*Math.cos(a),.24,.23,.24,i%3?colour:CREAM);
  }
  if(!tree)return;
  rod([0,.64,0],[.06,2,0],.122,WOOD);
  for(let i=0;i<6;i++){
    const a=i*TAU/6, x=Math.sin(a), z=Math.cos(a);
    const y=1.96+(i%2)*.21;
    rod([0,1.51,0],[x*.49,y,z*.49],.059,WOOD);
    part('fruit',x*.39,y,z*.39,1.07,.93,.96,i%2?0x749e3f:0x4a8b4b);
    part('fruit',x*.74,y-.23,z*.74,.18,.19,.18,0xf99a2e);
    part('leaf',x*.69-z*.19,y-.28,z*.69+x*.19,.16,.16,.16,BRASS);
  }
  part('fruit',0,2.42,0,1.18,.89,1.28,0x91ba48);
}

function lifeRing({part,box,rod},y,r) {
  rod([0,y+.53,0],[0,y+.53,.22],.067,BRASS);
  part('hoop',0,y,.16,r,r,r*1.35,CORAL);
  for(const s of [-1,1]){
    box(.45*r*s,y,.16,r*.107,r*.168,r*.15,CREAM);
    box(0,y+.45*r*s,.16,r*.168,r*.107,r*.15,CREAM);
  }
}

function lantern({disc,part,rod}) {
  for(const [y,w,h,c] of [[.18,.3,.39,DARK],[.41,.22,.09,BRASS],[1.65,.105,2.62,DARK],
          [2.84,.16,.07,BRASS],[2.97,.34,.10,DARK],[3.22,.31,.46,0xffe3a2],[3.46,.49,.08,DARK]])
    disc(0,y,0,w,h,c);
  part('pot',0,3.57,0,.52,.19,.52,TEAL,0,Math.PI);
  part('fruit',0,3.73,0,.15,.19,.15,BRASS);
  for(const s of [-1,1])for(const t of [-1,1])rod([s*.104,3,t*.104],[s*.15,3.45,t*.15],.035,DARK);
}

function bunting({face,rod,disc},span,first) {
  const count=Math.ceil(span/1.23);
  const p=t=>[span*t,5.86-1.34*(4*t*(1-t)),0];
  for(const u of first?[0,span]:[span]){
    rod([u,0,0],[u,6,0],.11,WOOD);
    disc(u,.3,0,.26,.61,TEAL);disc(u,6,0,.17,.16,BRASS);
  }
  for(let i=0;i<count;i++){
    const a=p((i+.15)/count), b=p((i+.85)/count), mid=p((i+.5)/count);
    rod(p(i/count),p((i+1)/count),.028,WOOD);
    mid[1]-=.9;mid[2]=.15+.22*Math.sin(i);
    face([CORAL,BRASS,TEAL,CREAM][i%4],a,b,mid);
    face(CREAM,a,b,[b[0],b[1]-.06,.025],[a[0],a[1]-.06,.025]);
  }
}

function fountain({disc,rod,part,face}) {
  const water = 0x4ed6d5;
  for(const [y,w,h,c] of [[.08,5.8,.19,STONE],[.38,5.35,.54,CREAM],[.57,5.43,.14,TEAL],
      [.67,5.53,.1,STONE],[.75,5.35,.07,CREAM],[.80,4.94,.06,water],[1.045,1.64,.48,STONE],
      [1.34,1.19,.31,CREAM],[1.56,2.3,.17,STONE],[1.66,2.36,.08,CREAM],[1.71,2.21,.06,water],
      [1.94,.41,.48,TEAL],[2.16,.56,.12,BRASS]])
    disc(0,y,0,w,h,c);
  for(let i=0;i<8;i++){
    const a=TAU*i/8;
    function jet(j){
      const r=.62+j*.163;
      return [Math.cos(a)*r,1.73+.96*Math.sin(Math.PI*j/10)-.91*j/10,Math.sin(a)*r];
    }
    for(let j=0;j<10;j++)rod(jet(j),jet(j+1),.066,j%3?water:0xadf2e4);
    for(const t of [9,10])part('fruit',...jet(t),.16,.16,.16,0xc9f7ef);
    part('fruit',Math.cos(a)*2.72,.39,Math.sin(a)*2.72,.21,.21,.21,BRASS);
  }
  const tip=i=>{
    const angle=i*TAU/10, r=i%2?.365:.88;
    return [Math.sin(angle)*r,2.9+Math.cos(angle)*r,0];
  };
  for(let i=0;i<10;i++)for(const side of [-1,1]){
    const a=tip(i),b=tip(i+1);
    face(i%2?BRASS:0xffcf5a,a,b,[0,2.88,.33*side]);
    // A second, perpendicular star stays legible from the opposite alley.
    face(i%2?BRASS:0xffcf5a,[0,a[1],a[0]],[0,b[1],b[0]],[.31*side,2.88,0]);
  }
}

function yacht({face,rod,box,part},colour,index) {
  // Longitudinal hull stations: beam and gunwale height taper towards the bow.
  const stations=[[-3,.69,.67],[-1.9,1.02,.62],[-.5,1.1,.63],[1.15,.92,.69],[2.6,.48,.84],[3.53,0,1.03]];
  function edge(i,s,t=1){
    const [x,w,h]=stations[i];
    return [x*(.92+.08*t),-.05+h*t,s*w*(.72+.28*t)];
  }
  for(let i=0;i<stations.length-1;i++){
    face(OAK,edge(i,1),edge(i,-1),edge(i+1,-1),edge(i+1,1));
    for(const s of [-1,1]){
      for(const [a,b,c] of [[0,.38,colour],[.38,.8,CREAM],[.8,1,WOOD]])
        face(c,edge(i,s,a),edge(i,s,b),edge(i+1,s,b),edge(i+1,s,a));
      rod(edge(i,s),edge(i+1,s),.071,CREAM);
      const foam=(j,width)=>[stations[j][0]*.95,-.011,s*(width+.73*stations[j][1])];
      face(0x8aecd8,foam(i,.04),foam(i,.17),foam(i+1,.19),foam(i+1,.04));
      if(i!==1)face(0xc4fff0,foam(i,.28),foam(i,.33),foam(i+1,.27));
    }
  }
  face(colour,edge(0,1,0),edge(0,-1,0),edge(0,-1),edge(0,1));
  for(const [y,w,h,d,c] of [[.81,2.5,.5,1.51,SALT],[1.2,2.13,.4,1.35,DARK],[1.45,2.49,.12,1.64,colour]])
    box(-.61,y,0,w,h,d,c);
  for(const u of [-1.62,-.93,-.24,.41])box(u,1.24,0,.079,.41,1.38,CREAM);
  for(const s of [-1,1]){
    part('hoop',-.92,.69,s*1.096,.67,.67,.79,CORAL);
    for(const t of [-1,1])box(-.92+t*.301,.69,s*1.096,.075,.096,.087,CREAM);
    for(const t of [-1,1])rod([.74,2.42,0],[t*2.31,.75,s*.48],.024,DARK);
  }
  if(index%3===0)return;
  rod([.74,.66,0],[.74,7.87,0],.084,WOOD);
  rod([.74,1.82,0],[-2.91,1.82,0],.08,WOOD);
  face(CORAL,[.74,7.82,0],[.74,7.34,0],[-.16,7.48,.09]);
  // Billow the mainsail; the jib is cut forward of the mast.
  const section=(t,f)=>[.67-(1-t)*3.49*f,1.91+t*5.23,Math.sin(f*Math.PI)*.73*(1-t)];
  for(let i=0;i<5;i++)for(let j=0;j<5;j++){
    const a=i/5,b=(i+1)/5,l=j/5,r=(j+1)/5;
    face(i===3||i===0?colour:SALT,section(a,l),section(a,r),section(b,r),section(b,l));
  }
  face(CREAM,[.88,6.53,0],[.91,1.52,.05],[3.3,1.2,0]);
}

function deck({box,part},width,depth) {
  const n=Math.ceil(width/.24), w=width/n;
  for(let i=0;i<n;i++)box((i+.5)*w-width/2,-.03,0,w-.011,.093,depth,[WOOD,OAK,0xc98050,0xcb8557][i%4]);
  for(const s of [-1,1]){
    box(0,.005,s*depth/2,width+.18,.09,.15,WOOD);
    for(let i=0;i<n;i+=2)
      part('post',(i+.5)*w-width/2,.018,s*(depth/2-.19),.043,.014,.043,DARK);
  }
}

function citrus({rod,part},h,w,tint) {
  rod([0,0,0],[.12,h*.51,0],.41,0x825238);
  for(let i=0;i<5;i++){
    const a=TAU*i/5,x=Math.sin(a)*w,z=Math.cos(a)*w;
    const y=h*(.56+(i%3)*.087);
    rod([.08,h*.34,0],[x*.27,y,z*.27],.14,WOOD);
    part('leaf',x*.245,y,z*.245,w*.72,h*.51,w*.63,i%2?0x5d9f56:tint,a);
    part('leaf',x*.215,y+.15*h,z*.215,w*.52,h*.38,w*.63,i%2?0x7cb450:0x98bd54,a);
    for(const j of [-1,1])
      part('leaf',x*.5-.12*j,y-.098*h+j*.11,z*.5,.19,.2,.19,j===1?BRASS:0xf89129);
  }
  part('leaf',0,h*.91,0,.73*w,.52*h,.74*w,0xa5c65a);
}

export function addPromenade(scene,data,rand,walkable) {
  const {frame,finish}=batches(scene);
  const {agency,fountain:pool,cafe,pier,bench:view,shop,workshop}=data.landmarks;
  const fixture=(id,x,z,yaw)=>{
    const item=data.furniture?.find(o=>o.id===id);
    return item?[item.x,item.z,item.yaw]:[x,z,yaw];
  };
  const reserved=[];
  function site(x,z,angle=0,radius=1.8) {
    reserved.push([x,z,radius]);
    return frame(x,z,angle);
  }
  // Fixtures sit outside traversable cells. Only flush inlays, the deck and
  // overhead flags extend onto the route, so C1 routes remain unobstructed.
  compass(scene,agency.x+.95,agency.z);
  for(const [x,z,angle,colour] of [
      [-40.6,4,.8,CORAL],[-37.5,.6,.9,TEAL],[...fixture("orange",-42.2,20,-.8),TEAL],
      [...fixture("teal",-38.8,23,-.8),BRASS]])
    bistro(site(x,z,angle,3),colour);
  const poles=[[-38,3],[-14.82,18.3],[-34.9,25]];
  for(let i=0;i<poles.length-1;i++){
    const [x,z]=poles[i], [a,b]=poles[i+1];
    bunting(site(x,z,-Math.atan2(b-z,a-x)),Math.hypot(a-x,b-z),i===0);
  }
  for(const [x,z] of [[-39.1,3.4],[-36,1.1],[-38.7,21.1],[-17,24],[-16.9,22.7],[-8,5],[-6,3.7],[-15,19.4]])
    planter(site(x,z),rand()>.5?CORAL:BRASS,x===-8||x===-15||x===-17);

  fountain(site(pool.x-3.8,pool.z+3.9,-.48,4.8));
  deck(frame(cafe.x+1,cafe.z+5,.26),11,5.1);
  for (const i of [-1,1]){
    bistro(site(...fixture(i<0?"terrace-west":"terrace-east",cafe.x+1+2.66*i,cafe.z+5.55-.71*i,.26)),i<0?CORAL:TEAL);
    planter(site(cafe.x+1+4.8*i,cafe.z+5.25-1.27*i),i<0?CORAL:BRASS);
  }
  deck(frame(pier.x,pier.z,.16),10,4.65);
  deck(frame(view.x,view.z,.61),12,3.94);
  bench(site(...fixture("bay-west",view.x-3,view.z-4,.61)));
  bench(site(...fixture("bay-east",view.x+4,view.z+3,.61+Math.PI)));
  bench(site(...fixture("square-south",-36.1,24.1,2.46)));
  bench(site(...fixture("square-north",-35.4,-2.95,1.15)));

  // Souvenir cart with a striped canopy and a rack of glazed pottery.
  const cart=site(shop.x-5,shop.z+4,2.37);
  cart.box(0,.6,0,2.24,.81,.88,TEAL);
  cart.box(0,1,0,2.36,.086,1,OAK);
  cart.box(0,.28,.45,2.22,.064,.039,BRASS);
  cart.box(0,.88,.45,2.22,.038,.039,BRASS);
  for(let i=-3;i<=3;i++)
    cart.box(i*.29,.58,.45,.16,.16,.034,i%2?BRASS:CREAM,0,0,Math.PI/4);
  for(const s of [-1,1]){
    cart.rod([s,0,0],[s,2.34,0],.083,WOOD);
    cart.part('hoop',s,.31,0,.65,.65,.8,DARK,Math.PI/2);
  }
  for(let j=-4;j<=4;j++){
    const colour=j%2?CORAL:CREAM;
    for(const s of [-1,1])cart.box(j*.291,2.29,.37*s,.291,.075,.85,colour,0,.45*s);
    cart.box(j*.291,2.04,.748,.291,.2,.046,colour);
    cart.part('pot',j*.207,1.17,.13,.185,.25,.185,j%2?BRASS:CREAM);
    cart.disc(j*.207,1.32,.13,.11,.073,TEAL);
  }
  const scope=site(workshop.x-1.5,workshop.z+1.3,.7);
  for(let i=0;i<3;i++)scope.rod([.43*Math.cos(i*TAU/3),0,.43*Math.sin(i*TAU/3)],[0,1.21,0],.076,WOOD);
  scope.rod([0,1.15,-.29],[0,1.56,.64],.17,BRASS);
  scope.rod([0,1.49,.49],[0,1.58,.71],.25,DARK);
  scope.rod([0,1.58,.71],[0,1.59,.73],.196,GLASS);

  for(const [x,z] of [[-36.6,-5.8],[-7.8,7.5],[-15.2,21.8],[-41.4,6.6],
        [-40.6,19.4],[-31.3,-20],[34,64],[41,68],[104,143],[116.2,143],[74,6.3]])
    lantern(site(x,z));
  for(const [x,z,yaw] of [[34,64,.16],[41,68,Math.PI+.16],[-7.8,7.5,-1.2],[74,6.3,3.4]])
    lifeRing(frame(x,z,yaw),1.27,.92);
  planter(site(113,146.7),BRASS);
  planter(site(108.4,138.2),CORAL);

  // Follow the OSM waterline. The ropes use short parabolic spans to avoid
  // cutting across corners or the public boarding access beside the pier.
  for(let i=1;i<data.shore.length;i++){
    const [x,z]=data.shore[i-1],[a,b]=data.shore[i];
    if(x < -16 || x > 106 || z < -10 || z > 58 || (x>=65 && x<76))continue;
    const span=Math.hypot(a-x,b-z);
    if(span<3)continue;
    const n=Math.ceil(span/3.65);
    const quay=frame(x,z,-Math.atan2(b-z,a-x));
    let continuous=false;
    for(let j=0;j<n;j++){
      const u=j*span/n;
      let blocked=false;
      for(let k=0;k<=12;k++){
        const t=(j+k/12)/n;
        if(walkable(x+t*(a-x),z+t*(b-z))){blocked=true;break;}
      }
      if(blocked){continuous=false;continue;}
      for(const v of continuous?[u+span/n]:[u,u+span/n]){
        quay.rod([v,0,0],[v,1.12,0],.174,WOOD);
        quay.disc(v,1.14,0,.219,.094,CREAM);
        quay.disc(v,.93,0,.185,.069,BRASS);
      }
      continuous=true;
      const sag=t=>[u+t*span/n,.84-.28*(4*t*(1-t)),0];
      for(let k=0;k<5;k++)quay.rod(sag(k/5),sag((k+1)/5),.051,STONE);
    }
  }
  const yachts=[[4,10,1.16],[13,5,-.94],[27,24,-.35],[41,25,.2],[61,28,.6],[81,34,-.2],
    [104,38,.35],[124,12,-.4],[137,41,-.25],[158,15,.5],[71,80,.1],[93,91,-.35],[120,92,.2],
    [16,41,.85],[80,18,.16],[174,65,.35],[114,70,.76],[161,86,.15]];
  yachts.forEach(([x,z,a],i)=>yacht(frame(x,z,a,.85+rand()*.52),[TEAL,CORAL,0x295fa0,BRASS][i%4],i));

  const landmarks=Object.values(data.landmarks);
  return {
    occupied:(x,z)=>reserved.some(([a,b,r])=>(a-x)**2+(b-z)**2<r*r),
    grove(x,z,h,w,leaf,i){
      if(!landmarks.some(p=>(p.x-x)**2+(p.z-z)**2<22**2)
          && (x+22)**2+(z-3)**2>24**2)return false;
      citrus(frame(x,z,i),Math.min(h,6.4),Math.min(w,4.9),leaf);
      return true;
    },
    finish
  };
}
