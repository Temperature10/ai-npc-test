import { useEffect, useMemo, useState } from "react";
import { archive, arms, recordedLines, type Archive, type Arm, type Entry } from "./meeting";

const params=new URLSearchParams(location.search);
export const direct=params.has("replay");
const startArm=params.get("arm");
const startFrame=params.get("at");

export function useReplay(active:boolean){
  const [list,setList]=useState<Entry[]>([]);
  const [id,setId]=useState(params.get("replay")||"L06-2");
  const [scene,setScene]=useState<Archive>();
  const [arm,setArm]=useState<Arm>(startArm==="M2"||startArm==="M0"?startArm:"M1");
  const [step,setStep]=useState<number>();
  const [playing,play]=useState(false);
  const [rate,speed]=useState(1);
  const [failed,setFailed]=useState(false);
  const [reload,retry]=useState(0);
  const current=scene?.id===id?scene:undefined;
  useEffect(()=>{
    if(!active){play(false);return}
    const controller=new AbortController(),{signal}=controller;
    setFailed(false);
    const error=()=>{if(!signal.aborted)setFailed(true)};
    if(!list.length)void archive<Entry[]>("",signal).then(setList,error);
    if(!current)void archive<Archive>("/"+encodeURIComponent(id),signal).then(setScene,error);
    return ()=>controller.abort();
  },[active,id,reload]); // Preserve the loaded branch when pausing or returning from live.
  const rows=useMemo(()=>current?recordedLines(current,arm):[],[arm,current]);
  const end=rows.length;
  // Address the public frame, not its array position. M0 omits the host windows.
  const start=startFrame==="vote"?end:Math.max(0,rows.findIndex(f=>f.key===startFrame));
  const index=Math.min(step??start,end),finished=!!end&&index===end;
  const now=rows[index];
  useEffect(()=>{
    if(!active||!playing||!now||finished)return;
    const ms=now.silent?950:Math.min(7700,1750+now.text.length*88);
    const t=setTimeout(()=>{
      setStep(index+1);
      if(index+1>=end)play(false);
    },ms/rate);
    return ()=>clearTimeout(t);
  },[active,playing,now,index,finished,end,rate]);
  function jump(n:number){play(false);setStep(Math.max(0,Math.min(end,n)))}
  function choose(value:string){play(false);setStep(0);setId(value)}
  function change(value:Arm){
    play(false);
    const other=current?recordedLines(current,value):[];
    const matched=other.findIndex(row=>row.key===now?.key);
    setStep(finished?Infinity:matched>=0?matched:now?.key==="W2"?5:0);
    setArm(value);
  }
  function restart(){setStep(0);play(true)}
  function toggle(){if(finished)restart();else play(!playing)}
  return {active,scene:current,list,id,choose,arm,change,arms,failed,retry:()=>retry(r=>r+1),
    playing,toggle,jump,rate,speed,restart,index,end,finished,rows:rows.slice(0,index+1)};
}
export type Replay=ReturnType<typeof useReplay>;
