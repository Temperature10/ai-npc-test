import * as T from 'three';
import { addArchitecture } from './architecture.js';

// Local metres in the X,Z plane. A single seed keeps foliage and moorings fixed across arms.
function random(seed) {
  return () => ((seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0) / 4294967296);
}

function poly(ctx, points, close = true) {
  ctx.beginPath();
  for (const [x,z] of points) ctx.lineTo(x,z);
  if (close) ctx.closePath();
}

function paintGround(scene, data, rand) {
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = 3072;
  const ctx = canvas.getContext('2d');
  ctx.scale(6,6); ctx.translate(256,256);
  ctx.lineJoin = ctx.lineCap = 'round';
  const sea = ctx.createLinearGradient(0,0,190,65);
  sea.addColorStop(0, '#60dec9'); sea.addColorStop(.5,'#2ab7c3'); sea.addColorStop(1,'#148da9');
  ctx.fillStyle = sea; ctx.fillRect(-256,-256,512,512);
  poly(ctx, data.shore, false);
  for (const [width, color] of [[28,'#8bf8c92b'],[14,'#98fff44a'],[4,'#d1ffef88'],[1,'#fffdf1']]) {
    ctx.strokeStyle = color; ctx.lineWidth = width; ctx.stroke();
  }
  for(let i=0;i<11500;i++) {
    ctx.fillStyle = i%4 ? '#d4fff44c' : '#005a7e18';
    ctx.fillRect(rand()*500-250,rand()*500-250,rand()*2.3+.12,rand()*.2+.05);
  }
  // The cut is deliberately closed inland, outside the playable part of the harbour.
  const mainland = [...data.shore,[140,-260],[-260,-260],[-260,265],[260,265],[260,136]];
  poly(ctx,mainland);
  ctx.fillStyle = '#b9d490'; ctx.fill();
  ctx.save(); ctx.clip();
  for(let i=0;i<19000;i++) {
    ctx.beginPath(); ctx.arc(rand()*500-250,rand()*500-250,rand()*2.6,.01,Math.PI*2);
    ctx.fillStyle=i%2?'#47784010':'#fbf4b71c';ctx.fill();
  }
  for (const b of data.buildings) {
    poly(ctx,b.footprint); ctx.fillStyle=ctx.strokeStyle='#e7d5ac';ctx.lineWidth=6;ctx.stroke();ctx.fill();
  }
  poly(ctx,data.shore,false);ctx.lineWidth=9;ctx.strokeStyle='#f4e5c2';ctx.stroke();
  poly(ctx,data.plaza);ctx.fillStyle='#f5dfb8';ctx.fill();
  for (const [extra,tint] of [[.6,'#bba986'],[0,'#ffedc7']]) {
    for(const r of data.roads){
      poly(ctx,r.points,r.area);
      ctx.lineWidth = r.width + extra;ctx.strokeStyle=tint;ctx.stroke();
      if(r.area){ctx.fillStyle=tint;ctx.fill();}
    }
  }
  for(let i=0;i<48000;i++) {
    ctx.fillStyle= i%2?'#795d3612':'#fffff825';
    ctx.fillRect(rand()*400-225,rand()*320-140,.65,.39);
  }
  for(const b of data.buildings){
    poly(ctx,b.footprint);ctx.strokeStyle='#836c583a';ctx.lineWidth=1.6;ctx.stroke();
  }
  ctx.restore();
  const texture = new T.CanvasTexture(canvas);
  texture.colorSpace = T.SRGBColorSpace;
  texture.anisotropy=4;
  const soil = new T.Mesh(new T.PlaneGeometry(512,512),new T.MeshStandardMaterial({map:texture,roughness:1}));
  soil.rotation.x=-Math.PI/2;
  soil.position.y=-.12; soil.receiveShadow=true; scene.add(soil);
  const pixels=ctx.getImageData(0,0,3072,3072).data;
  return (x,z)=> {
    const idx=(Math.floor((z+256)*6)*3072+Math.floor((x+256)*6))*4;
    return pixels[idx+1]>pixels[idx]+8 && pixels[idx]>pixels[idx+2]+10;
  };
}

function details(scene,data,rand,green) {
  const shapes = {
    cube:new T.BoxGeometry(), crown:new T.DodecahedronGeometry(.5,0),
    cone:new T.ConeGeometry(.5,1,9), trunk:new T.CylinderGeometry(.5,.5,1,10)
  };
  const batches = {}, ghost = new T.Object3D();
  function prop(key,x,y,z,w,h,d,color,yaw=0){
    ghost.position.set(x,y,z); ghost.rotation.set(0,yaw,0); ghost.scale.set(w,h,d);ghost.updateMatrix();
    (batches[key]??=[]).push([ghost.matrix.clone(),color]);
  }
  const [lo,top]=data.bounds;
  function street(x,z){
    for(let a=-2;a<=2;a++)for(let b=-2;b<=2;b++){
      if(data.grid[Math.round(z)-top+a]?.[Math.round(x)-lo+b]==='.')return true;
    }
    return false;
  }
  const trees = [];
  for(let i=0;i<4900;i++) {
    const x=rand()*407-229,z=rand()*327-158;
    if (!green(x,z) || street(x,z) || trees.some(p=>(p[0]-x)**2+(p[1]-z)**2<22))continue;
    trees.push([x,z]);
    const h = 3+rand()*6.5, w = 2.8+rand()*4;
    const leaf = [0x58985a,0x699f52,0x347e63,0x91b953,0x528e58,0x347258][i%6];
    prop('trunk',x,h*.24,z,.48,h*.48,.48,0x88573c);
    if(i%4) {
      prop('crown',x,h*.67,z,w,h*.79,w,leaf,rand()*3);
      prop('crown',x+w*.18,h*.89,z,w*.74,h*.53,w*.77,leaf,rand()*3);
    } else prop('cone',x,h*.72,z,2.8,h*1.24,2.8,0x317055);
  }
  for(let i=1; i<data.shore.length; i++) {
    const [x,z]=data.shore[i-1], [u,v]=data.shore[i];
    prop('cube',(x+u)/2,.08,(z+v)/2,Math.hypot(x-u,z-v)+.15,.46,.44,0xf6e4bf,-Math.atan2(v-z,u-x));
  }
  // Small boats moored inside the bay. Hull and mast shadows read even in survey view.
  for(const [x,z,a] of [[13,18,.5],[27,24,-.35],[41,25,.2],[61,28,.6],[81,34,-.2],
      [104,38,.35],[124,12,-.4],[137,41,-.25],[158,15,.5],[71,80,.1],[93,91,-.35],
      [120,92,.2],[16,41,.85],[80,18,.16],[174,65,.35],[114,70,.76],[161,86,.15]]) {
    const k=.68+rand()*.65;
    prop('crown',x,.48,z,4*k,2.7*k,11*k,0xfff8ee,a);
    prop('cube',x,1.35*k,z,2.3*k,.8*k,4.8*k,0xffffff,a);
    prop('cube',x,1.93*k,z,2.15*k,.48*k,3.6*k,rand()>.4?0x24729b:0xef7961,a);
    prop('trunk',x,4*k,z,.13*k,8*k,.13*k,0xe3d4b1);
  }
  const {x,z}=data.landmarks.fountain;
  for (const [tx,tz] of [[-37,6],[-37,17],[-28,11],[66,-2],[74,-1],[82,-4],[8,43],[-123,-38]]) {
    prop('trunk',tx,1.32,tz,.12,2.64,.12,0x82664c);
    prop('cone',tx,2.7,tz,3.15,.82,3.15,rand()<.5?0xf16c48:0xfff3d0);
    prop('trunk',tx,.8,tz,1.38,.12,1.38,0xfff2cf);
    for(const dx of [-1,1])prop('cube',tx+dx,.28,tz,.54,.56,.58,0xa76845);
  }
  for(const [tx,tz] of [[-31,13],[-32,-25]]){
    const px=tx+1.85;
    prop('trunk',px,.61,tz,.75,1.2,.75,0x374969);
    prop('crown',px,1.51,tz,.87,.88,.87,0xffbd8a);
    prop('trunk',px,1.87,tz,1.12,.21,1.12,0xae492e);
    prop('trunk',px,2.08,tz,.75,.28,.75,0xe78950);
    prop('trunk',px,2.88,tz,.47,.5,.47,0xffbe35);
  }
  for(let i=0;i<24;i++) {
    prop('cube',105.5+i*.4,.015,145-(i*.4-4.8)*.65,.39,.13,3.75,i%2?0xc88147:0xe5a868);
    prop('cube',32+i*.53,.015,66-(i*.53-5)*.22,.52,.13,2.5,i%2?0xc88147:0xe5a868);
  }
  prop('trunk',x,.28,z,3.1,.65,3.1,0xe8ceac);
  prop('trunk',x,.63,z,2.7,.12,2.7,0x57d3de);
  prop('trunk',x,1.08,z,.42,1.1,.42,0xffedcb);
  prop('trunk',x,1.58,z,1.54,.18,1.54,0xffedcb);
  for(const [kind, values] of Object.entries(batches)){
    const mesh = new T.InstancedMesh(shapes[kind],new T.MeshStandardMaterial({roughness:.9}),values.length);
    values.forEach(([matrix,color],i)=>{mesh.setMatrixAt(i,matrix);mesh.setColorAt(i,new T.Color(color));});
    mesh.castShadow=mesh.receiveShadow=true;scene.add(mesh);
  }
}

export function buildTown(scene, data) {
  const rand=random(831);
  scene.background=new T.Color('#227e95');
  const sun=new T.DirectionalLight('#fff1d4',2.18);
  sun.position.set(113,215,96);
  sun.castShadow=true;sun.shadow.mapSize.set(2048,2048);
  Object.assign(sun.shadow.camera,{left:-225,right:225,top:220,bottom:-220,far:620});
  sun.shadow.normalBias=.075;
  scene.add(new T.HemisphereLight('#fffcf5','#f5e0c7',1.65),sun);
  const green=paintGround(scene,data,rand);
  addArchitecture(scene,data.buildings);
  details(scene,data,rand,green);
}

export function traveller(scene) {
  const group=new T.Group();
  function part(geo,color,y) {
    const mesh=new T.Mesh(geo,new T.MeshStandardMaterial({color}));
    mesh.position.y=y;group.add(mesh);return mesh;
  }
  part(new T.CylinderGeometry(.33,.42,.8,10),0x247299,.83);
  part(new T.SphereGeometry(.32,12,10),0xffc693,1.49);
  part(new T.CylinderGeometry(.46,.46,.09,14),0xffc342,1.72);
  part(new T.CylinderGeometry(.29,.32,.25,14),0xffd275,1.86);
  part(new T.BoxGeometry(.52,.52,.27),0xe76b48,.9).position.z=-.34;
  const legs=[-1,1].map(side=>{
    const leg=part(new T.BoxGeometry(.23,.54,.26),0x243f60,.27);
    leg.position.x=.17*side;return leg;
  });
  scene.add(group);
  return {group, gait(phase){legs.forEach((leg,i)=>leg.rotation.x=(i?1:-1)*Math.sin(phase)*.58);}};
}
