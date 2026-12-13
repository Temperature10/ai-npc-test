import * as T from "three";
import type { HarborMap } from "../types";
import { canvas, painted, random } from "./shared";

// Lettering is an enamel texture in world space. No DOM overlays or font fetches.
function sign(){
  const ctx=canvas(1536,288);
  const wash=ctx.createLinearGradient(0,0,0,288);
  wash.addColorStop(0,"#20454a");wash.addColorStop(.5,"#173538");wash.addColorStop(1,"#0a232a");
  ctx.fillStyle=wash;ctx.fillRect(0,0,1536,288);
  for(const pad of [11,21]){
    ctx.lineWidth=pad===11?5:2;ctx.strokeStyle="#d5aa62";
    ctx.strokeRect(pad,pad,1536-pad*2,288-pad*2);
  }
  ctx.textAlign="center";ctx.textBaseline="middle";
  ctx.font='bold 171px "STSong","SimSun",serif';
  ctx.fillStyle="#fff1c3";ctx.shadowColor="#010e16";ctx.shadowOffsetY=9;
  ctx.letterSpacing="26px";ctx.fillText("万事屋",780,122);
  ctx.shadowOffsetY=0;ctx.letterSpacing="12px";ctx.fillStyle="#e0bc80";
  ctx.font="bold 35px Georgia";ctx.fillText("PORTO   •   SERVIZI",772,232);
  for(const side of [-1,1]){
    ctx.save();ctx.translate(768+side*544,144);
    for(const r of [72,80]){ctx.beginPath();ctx.arc(0,0,r,0,Math.PI*2);ctx.stroke()}
    for(let i=0;i<8;i++){
      ctx.beginPath();ctx.moveTo(0,-(i%2?42:81));ctx.lineTo(-12,0);ctx.lineTo(0,0);ctx.fill();
      ctx.rotate(Math.PI/4);
    }
    for(const d of [-1,1])ctx.fillRect(99*d,-2,95*d,4);
    ctx.restore();
  }
  return painted(ctx);
}

function clockFace() {
  const ctx=canvas(384);
  ctx.fillStyle="#f8dfac";ctx.fillRect(0,0,384,384);
  ctx.translate(192,192);ctx.fillStyle="#25353a";
  ctx.font="bold 35px Georgia";ctx.textAlign="center";ctx.textBaseline="middle";
  for(let i=0;i<60;i++){
    const a=i*Math.PI/30;
    ctx.save();ctx.rotate(a);ctx.fillRect(-2,-177,i%5?2:5,i%5?8:18);ctx.restore();
    if(!(i%5))ctx.fillText(String(i/5||12),132*Math.sin(a),-132*Math.cos(a));
  }
  ctx.beginPath();ctx.arc(0,0,12,0,7);ctx.fill();
  return painted(ctx);
}

function noticeboard(map:HarborMap,cartography:boolean){
  const ctx=canvas(640,768),rnd=random(5467);
  ctx.fillStyle="#603a20";ctx.fillRect(0,0,640,768);
  for(let i=0;i<6800;i++){
    ctx.fillStyle=i%2?"#ecc29e24":"#2209002c";
    ctx.fillRect(640*rnd(),768*rnd(),1+rnd()*8,2+rnd());
  }
  ctx.textAlign="center";
  ctx.fillStyle="#213a3b";ctx.fillRect(5,7,630,86);
  ctx.font='bold 46px "SimSun",serif';ctx.fillStyle="#ffe1a2";
  ctx.letterSpacing="9px";ctx.fillText(cartography?"风帆港导览":"委托公告栏",324,66);
  if(cartography){
    ctx.fillStyle="#e7d3ac";ctx.fillRect(20,105,600,638);
    ctx.save();ctx.beginPath();ctx.rect(30,120,580,610);ctx.clip();
    ctx.translate(323,365);ctx.scale(1.9,1.9);
    ctx.fillStyle="#7aabac";ctx.beginPath();
    for(const [x,z] of map.shore)ctx.lineTo(x,z);
    ctx.lineTo(295,250);ctx.fill();
    ctx.lineWidth=1;ctx.strokeStyle="#b48b5b";
    for(const {points} of map.roads){
      ctx.beginPath();for(const [x,z] of points)ctx.lineTo(x,z);ctx.stroke();
    }
    ctx.fillStyle="#967054";
    for(const b of map.buildings){
      ctx.beginPath();for(const [x,z] of b.footprint)ctx.lineTo(x,z);ctx.fill();
    }
    for(const p of Object.values(map.landmarks)){
      ctx.beginPath();ctx.arc(p.x,p.z,4,0,7);ctx.fillStyle="#962a18";ctx.fill();
      ctx.strokeStyle="#fff1c3";ctx.stroke();
    }
    ctx.restore();
    ctx.letterSpacing="6px";ctx.fillStyle="#244d51";ctx.font="bold 38px Georgia";
    ctx.fillText("PORTO",315,675);
    ctx.letterSpacing="0px";ctx.font="17px Georgia";ctx.fillText("© OpenStreetMap contributors  ·  ODbL",315,715);
  }else{
    const items=["寻访启事","茶座来信","潮汐演示会","观海木栈道","海星喷泉","客运码头"];
    for(let i=0;i<6;i++){
      ctx.save();ctx.translate(123+i%3*197,264+Math.floor(i/3)*306);
      ctx.rotate(rnd()*.21-.102);
      ctx.fillStyle="#20130fc9";ctx.fillRect(-83,-132,184,272);
      ctx.fillStyle=["#e9ca93","#f2e0bb","#c8d6c0"][i%3];ctx.fillRect(-91,-137,182,267);
      ctx.strokeStyle="#986846";ctx.strokeRect(-81,-127,162,247);
      ctx.fillStyle="#542e21";ctx.font='bold 24px "SimSun",serif';ctx.letterSpacing="2px";ctx.fillText(items[i],0,-76,154);
      ctx.fillStyle="#946748";
      for(let j=0;j<8;j++)ctx.fillRect(-66,-46+j*15,85+rnd()*44,3);
      ctx.fillStyle="#932d22";ctx.beginPath();ctx.arc(43,88,20,0,7);ctx.fill();
      ctx.fillStyle="#653421";ctx.beginPath();ctx.arc(2,-116,9,0,7);ctx.fill();
      ctx.fillStyle="#f9c977";ctx.beginPath();ctx.arc(0,-119,6,0,7);ctx.fill();
      ctx.restore();
    }
  }
  return painted(ctx);
}

// A screen-printed ferry poster for the shaded ends of the station.
function ferryPoster(){
  const ctx=canvas(512,704);
  ctx.fillStyle="#edd9aa";ctx.fillRect(0,0,512,704);
  const sky=ctx.createLinearGradient(0,40,0,500);
  sky.addColorStop(0,"#206477");sky.addColorStop(1,"#f0c07f");
  ctx.fillStyle=sky;ctx.fillRect(20,20,472,522);
  ctx.fillStyle="#ffe4a4";ctx.beginPath();ctx.arc(339,205,102,0,Math.PI*2);ctx.fill();
  function poly(tint:string,points:number[][]){
    ctx.fillStyle=tint;ctx.beginPath();for(const [x,y] of points)ctx.lineTo(x,y);ctx.fill();
  }
  poly("#3e7164",[[20,257],[76,228],[200,269],[260,334],[20,413]]);
  poly("#234956",[[20,187],[70,236],[129,239],[120,262],[205,361],[20,387]]);
  ctx.fillStyle="#196174";ctx.fillRect(20,342,472,200);
  for(let i=0;i<30;i++){
    ctx.fillStyle=i%2?"#8bc7c6":"#e3c078";
    ctx.fillRect(47+(i*113)%339,351+i*6,15+i%4*21,3);
  }
  poly("#9d3729",[[55,418],[285,439],[455,395],[387,458],[119,471]]);
  poly("#fff2c6",[[94,398],[259,76],[246,405]]);
  poly("#ead1a5",[[276,128],[419,372],[267,402]]);
  ctx.fillStyle="#233c45";ctx.fillRect(254,58,8,382);
  poly("#b03b2b",[[256,58],[256,95],[154,77]]);
  ctx.fillStyle="#173d45";ctx.font="bold 86px Georgia";ctx.textAlign="center";
  ctx.fillText("RIVIERA",256,632,435);
  ctx.font="bold 21px Georgia";ctx.letterSpacing="7px";ctx.fillText("PORTO  LEVANTE",256,676);
  return painted(ctx);
}

export function lettering(parent:T.Group,map:HarborMap){
  function plaque(geo:T.BufferGeometry,tex:T.Texture,x:number,y:number,z:number){
    const material=new T.MeshStandardMaterial({map:tex,emissiveMap:tex,emissive:0xffffff,
      emissiveIntensity:.26,roughness:.53});
    const face=new T.Mesh(geo,material);
    face.position.set(x,y,z);face.receiveShadow=true;
    parent.add(face);
  }
  plaque(new T.PlaneGeometry(3.93,.736),sign(),0,3.366,2.107);
  plaque(new T.CircleGeometry(.359,56),clockFace(),0,4.273,2.049);
  for(const i of [-1,1]){
    plaque(new T.PlaneGeometry(1.205,1.423),noticeboard(map,i>0),2.304*i,1.85,1.657);
  }
  const poster=ferryPoster();
  const casing=new T.MeshStandardMaterial({map:poster,emissiveMap:poster,emissive:0xffffff,emissiveIntensity:.28,roughness:.73});
  for(const side of [-1,1]){
    const end=new T.Mesh(new T.PlaneGeometry(.856,1.106),casing);
    end.rotation.y=Math.PI*.5*side;end.position.set(3.202*side,1.851,0);parent.add(end);
  }
  const ink=new T.MeshBasicMaterial({color:0x1c3433});
  function hand(len:number,width:number){
    const needle=new T.Mesh(new T.BoxGeometry(width,len,.011).translate(0,len*.4,0),ink);
    needle.position.set(0,4.273,2.061);
    parent.add(needle);return needle;
  }
  const hour=hand(.187,.028),minute=hand(.275,.018);
  let previous="";
  return (clock:string)=>{
    if(previous===clock)return;
    previous=clock;
    const [h,m]=clock.split(":").map(Number);
    if(!Number.isFinite(h+m))return;
    hour.rotation.z=-(h+m/60)*Math.PI/6;
    minute.rotation.z=-m*Math.PI/30;
  };
}
