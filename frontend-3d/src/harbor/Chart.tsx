import { useEffect, useMemo, useRef } from "react";
import type { HarborMap, Pair, State, Point } from "./types";

export function drawChart(map: HarborMap) {
  const c = document.createElement("canvas");
  const [x0,z0,x1,z1]=map.bounds;
  c.width=(x1-x0)*4; c.height=(z1-z0)*4;
  const ctx=c.getContext("2d")!;
  ctx.scale(4,4);ctx.translate(-x0,-z0);
  ctx.fillStyle="#69bdc9"; ctx.fillRect(x0,z0,x1-x0,z1-z0);
  function path(points: Pair[],close=false) {
    ctx.beginPath(); points.forEach(([x,z],i)=>i?ctx.lineTo(x,z):ctx.moveTo(x,z));
    if (close) ctx.closePath();
  }
  path([...map.shore,[140,-260],[-260,-260],[-260,265],[260,265],[260,136]],true);
  ctx.fillStyle="#c3d7ac";ctx.fill();
  ctx.strokeStyle="#b4e5da";ctx.lineWidth=3;ctx.stroke();
  ctx.fillStyle="#fff2cc";
  map.grid.forEach((line,j)=>{
    for (const run of line.matchAll(/\.+/g)) ctx.fillRect(x0+run.index!-.5,z0+j-.5,run[0].length,1);
  });
  map.buildings.forEach(b=>{
    path(b.footprint,true);ctx.fillStyle="#d89e7a";ctx.fill();
    ctx.strokeStyle="#ffe3b8";ctx.lineWidth=.65;ctx.stroke();
  });
  return c;
}

function coordinates(map:HarborMap,p:Point){
  const [x,z,X,Z]=map.bounds;
  return {left:((p.x-x)/(X-x)*100)+"%",top:((p.z-z)/(Z-z)*100)+"%"};
}
export function Chart({map,state,small=false,go}: {
  map:HarborMap; state:State; small?:boolean; go?:(id:string)=>void;
}) {
  const canvas=useRef<HTMLCanvasElement>(null);
  const source=useMemo(()=>drawChart(map),[map]);
  useEffect(()=>{
    const c=canvas.current!,ctx=c.getContext("2d")!;
    const [x,z]=map.bounds;
    const span=small?92:source.width/4;
    const scale=c.width/span;
    const left=small?state.player.x-span/2:x, top=small?state.player.z-span/2:z;
    ctx.setTransform(scale,0,0,scale,-left*scale,-top*scale);
    ctx.fillStyle="#69bdc9";ctx.fillRect(left,top,span,c.height/scale);
    ctx.drawImage(source,x,z,source.width/4,source.height/4);
    ctx.beginPath();ctx.moveTo(state.player.x,state.player.z);
    for (const [u,v] of state.route) ctx.lineTo(u,v);
    ctx.strokeStyle="#ee572a";ctx.lineWidth=2;ctx.lineCap="round";ctx.lineJoin="round";ctx.stroke();
    for (const p of state.people){
      ctx.beginPath();ctx.arc(p.x,p.z,small?1.9:2.6,0,Math.PI*2);
      ctx.fillStyle=p.id===state.quest.npc?"#f6702a":"#12454d";ctx.fill();
      ctx.strokeStyle="#fff";ctx.lineWidth=.8;ctx.stroke();
    }
    ctx.save();
    ctx.translate(state.player.x,state.player.z);
    ctx.rotate(-state.player.yaw);
    const r=small?4:6;
    ctx.beginPath();ctx.moveTo(0,r);ctx.lineTo(-r*.75,-r*.7);
    ctx.lineTo(0,-r*.42);ctx.lineTo(r*.75,-r*.7);ctx.closePath();
    ctx.strokeStyle="#fff";ctx.lineWidth=2;ctx.stroke();ctx.fillStyle="#e54a21";ctx.fill();
    ctx.restore();
  },[source,map,small,state]);
  return <div className={small?"chart mini":"chart"}>
    <canvas ref={canvas} width={small?320:source.width} height={small?320:source.height}/>
    {!small&&Object.entries(map.landmarks).map(([k,p])=>
      <button key={k} style={coordinates(map,p)} className={state.quest.place===k?"target":""}
        onClick={()=>go?.(k)}>{p.name}</button>)}
  </div>;
}
