import { useEffect, useRef, useState } from "react";
import type { Council } from "../types";
import { gameLine, readDiscussion, type Line, type Plan } from "./meeting";

export function useDiscussion(token:string,report:Council|null,save:(value:Council|null)=>void){
  const [mode,setMode]=useState(report?.moderator_mode??"policy");
  const [context,setContext]=useState(report?.context??"witness");
  const [running,setRunning]=useState<"council"|"reconsider"|"">("");
  const [rows,append]=useState<Line[]>(()=>report?.turns.filter(t=>t.role_type!=="vote").map(gameLine)??[]);
  const [plan,update]=useState<Plan>();
  const [count,received]=useState(0);
  const [error,setError]=useState("");
  const active=useRef<AbortController|null>(null);
  useEffect(()=>()=>{
    const stream=active.current;
    active.current=null;
    stream?.abort();
  },[]);

  async function run(kind:"council"|"reconsider"){
    if(active.current)return;
    const controller=active.current=new AbortController();
    setRunning(kind);setError("");received(0);
    if(kind==="council"){append([]);update(undefined);save(null)}
    const data:Record<string,string>=kind==="council"?{kind,mode,context}:{kind,target:report!.round_id};
    try {
      await readDiscussion(token,data,controller,event=>{
        if(active.current!==controller)return;
        if(event.kind==="line"){
          append(old=>[...old,gameLine(event.line)]);update(event.plan);
        }else if(event.kind==="ballot")received(event.received);
        else if(event.kind==="result"){
          save(event.report);
          append(event.report.turns.filter(t=>t.role_type!=="vote").map(gameLine));
        }
      });
    }catch(e){
      if(active.current===controller)setError(controller.signal.reason==="timeout"?"等待超时，已停止后续发言。":
        controller.signal.aborted?"已取消，保留已公开的记录。":e instanceof Error?e.message:"连接中断，请重试。");
    }finally{
      if(active.current===controller){active.current=null;setRunning("");received(0)}
    }
  }
  return {mode,setMode,context,setContext,running,rows,plan,count,error,run,cancel:()=>active.current?.abort()};
}
