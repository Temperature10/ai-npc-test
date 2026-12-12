import * as T from 'three';
import {buildTown, traveller} from './town.js';

const el=id=>document.getElementById(id);
const put=(id,str)=>{el(id).textContent=str};
let timer;
function notify(message) {
  clearTimeout(timer); put('note',message);el('note').hidden=false;
  timer=setTimeout(()=>el('note').hidden=true,3000);
}
const names={scripted:'纯脚本',static:'静态简报',retrieval:'动态检索'};
const {map,tasks}=await fetch('/api/scene').then(r=>r.json());
const scene=new T.Scene(), cam=new T.OrthographicCamera(-1,1,1,-1,.1,1100);
const renderer=new T.WebGLRenderer({antialias:true, powerPreference:'high-performance'});
renderer.setPixelRatio(Math.min(window.devicePixelRatio,1.6));
renderer.shadowMap.enabled=true;
renderer.shadowMap.autoUpdate=false;renderer.shadowMap.needsUpdate=true;
renderer.shadowMap.type=T.PCFSoftShadowMap;
const canvas=renderer.domElement;el('island').appendChild(canvas);
buildTown(scene,map);
const avatar=traveller(scene), model=avatar.group;
const ring=new T.Mesh(new T.RingGeometry(.73,.96,36),new T.MeshBasicMaterial({color:0xff6834,depthTest:false}));
ring.rotation.x=-Math.PI/2;ring.renderOrder=3;model.add(ring);
const trail=new T.InstancedMesh(new T.SphereGeometry(1,7,5),new T.MeshBasicMaterial({
  color:0xfe752c,depthTest:false,transparent:true,opacity:.96}),map.grid.length*4);
trail.count=0;trail.frustumCulled=false;trail.renderOrder=2;scene.add(trail);
const pins=Object.entries(map.landmarks).map(([id,p])=>{
  const b=document.createElement('button');b.className='pin';b.textContent=p.name;
  b.title='步行前往'+p.name;b.dataset.place=id;b.onclick=()=>navigate(id);
  el('pins').appendChild(b);return {b,id,pos:new T.Vector3(p.x,2.8,p.z)};
});
let task=0, mode='retrieval', protocol='matched', state, frozen=false, epoch=0;
let wide=true, yaw=-.42, tilt=.93, span=200, followSpan=54, changed=true;
let auto=false,destination='',sprinting=false,drag=null,keys=new Set(), turn=0;
let points=[],phase=0, nextMove=0;
const focus=new T.Vector3(),tmp=new T.Vector3();
function resize(){
  renderer.setSize(innerWidth,innerHeight);changed=true;
}
window.addEventListener('resize',resize);resize();
function camera(){
  const aspect=innerWidth/innerHeight;
  const h=wide?Math.max(254,386/aspect):followSpan;
  span=h;
  focus.set(...(wide?[-6,0,13]:[model.position.x,1.3,model.position.z]));
  cam.left=-h*aspect/2;cam.right=-cam.left;cam.top=h/2;cam.bottom=-h/2;
  cam.position.set(450*Math.sin(yaw)*Math.cos(tilt),450*Math.sin(tilt),450*Math.cos(yaw)*Math.cos(tilt)).add(focus);
  cam.lookAt(focus);cam.updateProjectionMatrix();cam.updateMatrixWorld();
  model.scale.setScalar(Math.max(1,span/84));
  const occupied=[];
  const active=state?.view.needs_ask?state.view.at:state?.view.target;
  for(const {b,id,pos} of pins.slice().sort((a,b)=>Number(b.id===active)-Number(a.id===active))){
    const v=tmp.copy(pos).project(cam);
    const x=(v.x+1)*innerWidth/2, y=(1-v.y)*innerHeight/2-9;
    b.classList.toggle('active',id===active);
    b.textContent=map.landmarks[id].name+(id===active&&state.view.needs_ask?' · '+state.view.npc:'');
    b.hidden=x<38||y<38||x>innerWidth-38||y>innerHeight+10||
      occupied.some(([a,c])=>Math.abs(a-x)<94&&Math.abs(c-y)<37);
    if(!b.hidden){b.style.left=x+'px';b.style.top=y+'px';occupied.push([x,y]);}
  }
  put('overview',wide?'跟拍':'全图');
}
function drawTrail(){
  const matrix=new T.Matrix4(), scale=Math.max(.29,span/210);
  trail.count=0;
  for(let i=0;i<state.route.length;i+=wide?4:2){
    const [x,z]=state.route[i];
    matrix.makeScale(scale,scale,scale).setPosition(x,.5,z);
    trail.setMatrixAt(trail.count++,matrix);
  }
  trail.instanceMatrix.needsUpdate=true;
}
function toggleView(){
  wide=!wide;
  if(wide){yaw=-.42;tilt=.93;}
  changed=true;
}
function zoom(factor){
  if(wide && factor>1)return;
  if(wide && factor<1){wide=false;followSpan=128;}
  else if(followSpan*factor>160)wide=true;
  else followSpan=T.MathUtils.clamp(followSpan*factor,18,160);
  changed=true;
}
el('overview').onclick=toggleView;el('plus').onclick=()=>zoom(.72);el('minus').onclick=()=>zoom(1.38);
canvas.onwheel=e=>{e.preventDefault();zoom(e.deltaY<0?.89:1.12)};
canvas.oncontextmenu=e=>e.preventDefault();
canvas.onpointerdown=e=>{
  canvas.setPointerCapture(e.pointerId);
  if(e.button===2)sprinting=true;else drag=[e.clientX,e.clientY];
};
canvas.onpointermove=e=>{
  if(!drag)return;
  yaw-=(e.clientX-drag[0])*.006;
  tilt=T.MathUtils.clamp(tilt+(e.clientY-drag[1])*.006,.50,1.42);
  drag=[e.clientX,e.clientY];changed=true;
};
function release(){sprinting=false;drag=null;}
canvas.onlostpointercapture=release;
window.onblur=()=>{keys.clear();release()};
window.onkeydown=e=>{
  if(el('lab').open||e.altKey||e.metaKey||e.ctrlKey)return;
  if(/^Key[WASD]$/.test(e.code)){keys.add(e.code);auto=false;if(wide)toggleView()}
  if(e.repeat)return;
  if(e.code==='KeyE')interact();
  if(e.code==='KeyV')toggleView();
  if(e.code==='Escape'){auto=false;update()}
};
window.onkeyup=e=>keys.delete(e.code);
function direction(){
  const dx=Number(keys.has('KeyD'))-Number(keys.has('KeyA'));
  const dz=Number(keys.has('KeyS'))-Number(keys.has('KeyW'));
  const x=dx*Math.cos(yaw)+dz*Math.sin(yaw),z=dz*Math.cos(yaw)-dx*Math.sin(yaw);
  if(!dx&&!dz)return '';
  const a=x>0?'E':'W',b=z>0?'S':'N';
  const ratio=Math.abs(x)/(Math.abs(x)+Math.abs(z));
  const old=turn;turn=(turn+ratio)%1;
  return turn<old||ratio===1?a:b;
}
function update(){
  if(!state)return;
  changed=true;
  const v=state.view, dest=v.needs_ask?v.at:v.target;
  put('title',tasks[task].title);put('story',tasks[task].description);put('number','0'+(task+1)+' / 03');
  put('badge',names[mode]+' · '+(protocol==='matched'?'相同证据':'同事实池'));
  el('notice').hidden=!v.demo||!v.speech||v.done;
  if(v.demo){
    put('badge','记忆演示 · 不计分');
    put('story',!v.received?'会场已改，帕姆还没收到消息。先问路，再投递通知。':
      v.reminded?'帕姆收到消息，主动改口一次。再次投递同一份通知试试。':'帕姆已知情，回联络站和他碰面。');
    put('notice',v.received?'再次投递同一份通知':'投递工坊的改址通知');
  }
  put('speech',v.speech?v.speaker+'　'+v.speech:'');el('speech').hidden=!v.speech;
  put('brief',v.done?'已完成委托，行程已记录。':v.needs_ask&&state.near===v.at?'「'+v.question+'」':v.hint);
  put('metres','步行 '+state.metres+' m');put('where',map.landmarks[state.near]?.name||'港口街巷');
  let label;
  if(v.done)label=task===tasks.length-1?'再从第一项开始 ↻':'下一项委托 →';
  else if(auto&&state.route.length)label='暂停前往'+map.landmarks[destination].name+' · '+state.route.length+' m';
  else if(!v.needs_ask&&state.near&&state.near!==v.at)label='在'+map.landmarks[state.near].name+'签到';
  else if(v.needs_ask&&state.near===v.at)label='询问'+v.npc+'　[E]';
  else label='步行前往'+map.landmarks[dest].name+' →';
  put('action',label);el('action').disabled=false;el('action').dataset.done=v.done;
  [...el('tasks').children].forEach((b,i)=>b.setAttribute('aria-pressed',i===task));
}
async function send(command, payload={}){
  if(frozen&&command!=='start')return false;
  frozen=true;
  const version=epoch, previous=state;
  try{
    const r=await fetch('/api/play',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({command,token:state?.token,...payload})});
    const result=await r.json();if(version!==epoch)return false;
    if(!r.ok)throw new Error(result.error);
    state=result;
    if(command==='start'){
      model.position.set(state.position[0],0,state.position[1]);points=[];
    }else if(command==='walk'){
      points.push(...previous.route.slice(0,previous.route.length-state.route.length));
      if(!state.route.length)auto=false;
    }else if(command==='step'&&state.metres!==previous.metres)points.push(state.position);
    if(command==='checkin'||command==='notice'||(command==='ask'&&!state.view.speech))notify(state.feedback);
    update();return true;
  }catch(error){auto=false;notify(error.message);return false}
  finally{if(version===epoch)frozen=false;}
}
function start(i,demo=false){
  epoch++;task=i;auto=false;keys.clear();wide=true;yaw=-.42;tilt=.93;
  el('note').hidden=true;el('action').disabled=true;
  return send('start',{task:tasks[i].id,mode,protocol,demo});
}
async function navigate(id){
  if(!state||frozen)return;
  auto=false;keys.clear();destination=id;
  if(await send('navigate',{destination:id})){
    auto=state.route.length>0;if(!auto)notify('你已经在这里了');
    update();
  }
}
function interact(){
  if(frozen||!state)return;
  const v=state.view;
  if(v.done)return start((task+1)%tasks.length);
  if(auto){auto=false;update();return}
  if(v.needs_ask&&state.near===v.at)return send('ask');
  if(!v.needs_ask&&state.near&&state.near!==v.at)return send('checkin');
  return navigate(v.needs_ask?v.at:v.target);
}
el('action').onclick=interact;el('reset').onclick=()=>start(task,Boolean(state?.view.demo));
el('demo').onclick=()=>{el('lab').close();start(1,true)};
el('notice').onclick=()=>{auto=false;send('notice')};
tasks.forEach(({title},i)=>{
  const b=document.createElement('button'),n=document.createElement('i');
  n.textContent='0'+(i+1);b.append(n,title);b.onclick=()=>start(i);el('tasks').append(b);
});
let report;
function results(){
  const p=el('protocol').value;
  put('explain',p==='matched'?'每轮给三组同一份可见原文，核对它们能否使用相同线索。':
    '居民持有相同记录。脚本查固定规则，静态组读手册，动态组按问题查找本人收到的通知。');
  el('results').replaceChildren();
  if(!report)return;
  for(const [id,r] of Object.entries(report[p].summary)){
    const row=el('results').insertRow();
    for(const val of [names[id],r.fact_correct+'/'+r.n,r.action_valid+'/'+r.n,r.success+'/'+r.n,r.distance_m+' m'])
      row.insertCell().textContent=val;
  }
}
el('study').onclick=async()=>{
  auto=false;keys.clear();update();
  el('mode').value=mode;el('protocol').value=protocol;
  el('lab').showModal();results();
  report??=await fetch('/api/experiment').then(r=>r.json());results();
};
el('protocol').onchange=results;
el('apply').onclick=()=>{mode=el('mode').value;protocol=el('protocol').value;el('lab').close();start(task)};
let last=performance.now();
function frame(now){
  const dt=Math.min(.15,(now-last)/1000);last=now;
  if(!frozen && !el('lab').open && now>=nextMove&&points.length<3){
    if(keys.size){
      const key=direction();
      if(key)send('step',{keys:key});
      nextMove=now+(sprinting?68:130);
    }else if(auto&&state?.route.length){
      send('walk',{steps:wide?5:2});nextMove=now+(wide?112:120);
    }
  }
  let remaining=dt*(auto?(wide?45:17):points.length>1?35:sprinting?15:8);
  while(points.length&&remaining>0){
    const [x,z]=points[0],pos=model.position;
    const dx=x-pos.x,dz=z-pos.z,d=Math.hypot(dx,dz);
    if(d>0)model.rotation.y=Math.atan2(dx,dz);
    if(d<=remaining){pos.set(x,0,z);points.shift();remaining-=d}
    else {pos.x+=dx*remaining/d;pos.z+=dz*remaining/d;remaining=0}
    phase+=Math.min(d,1);avatar.gait(points.length?phase:0);changed=true;
  }
  if(changed&&state){camera();drawTrail();renderer.render(scene,cam);changed=false}
  requestAnimationFrame(frame);
}
await start(0);
requestAnimationFrame(frame);
