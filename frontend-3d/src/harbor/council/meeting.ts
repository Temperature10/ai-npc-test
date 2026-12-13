import type {Council} from "../types";

export const modes:Record<string,string>={none:"无主持",rule:"规则提醒",policy:"策略主持"};
export const situations:Record<string,string>={witness:"目击者在场",withheld:"消息未送达",relay:"获准转述",dry:"天气晴好"};
export const arms={M0:"无主持",M1:"规则主持",M2:"模型主持"};
export type Arm=keyof typeof arms;
export const names:Record<string,string>={zhongli:"钟离",herta:"大黑塔",aventurine:"砂金",nicole:"妮可",hutao:"胡桃",pompom:"帕姆"};
const actors=Object.fromEntries(Object.entries(names).map(([id,name])=>[name,id]));
export function roster(five:boolean,host:boolean){
  return ["zhongli",...(five?["hutao"]:[]),...(host?["pompom"]:[]),"herta","aventurine","nicole"];
}
export const portrait=(id:string)=>"/3d/ui/avatars/"+id+".svg";
export type Shot={five:boolean; host:boolean; actor:string; frame:HTMLDivElement};
export type Plan={parts:string[];cost:number;concerns:string[]};
export type Entry={id:string;title:string};
type Post={index:string;speaker:string;text:string};
type SavedPlan={parts:string[];cost:number;legal:boolean;feasible:boolean;violations:Record<string,string[]>};
type SavedResult=SavedPlan & {yes:number;valid_votes:number;fallback:boolean};
export type Archive=Entry & {
  notice:string;posts:Post[];target:string;initial:SavedPlan;fault:boolean;
  arms:Record<Arm,{frames:(Post & {status:string})[];result:SavedResult;first:string}>;
};
export type Line={key:string;actor:string;name:string;text:string;badge:string;silent?:boolean};
export type Decision={plan:Plan;yes:number;valid:number;total:number;passed:boolean;issues:string[];warning:string};
type Turn=Council["turns"][number];
export type Update={kind:"line";line:Turn;plan:Plan}|{kind:"ballot";received:number}|
  {kind:"result";report:Council}|{kind:"error";message:string};

export function gameLine(t:Turn):Line{
  const {speaker,role_type:role,turn}=t;
  return {key:role+"-"+turn,actor:names[speaker]?speaker:"",name:names[speaker]??"议题",
    text:t.speech,badge:role==="moderator"?"主持干预":role==="agenda"?"开场":role==="proposal"?"提交终案":"S"+turn};
}

const silence:Record<string,string>={pass:"本轮未干预",skip:"本轮未发言",failed:"这次发言未能记录"};
export function recordedLines(scene:Archive,arm:Arm):Line[]{
  const branch=scene.arms[arm];
  return branch.frames.filter(f=>f.status!=="absent").map(f=>({
    key:f.index,actor:actors[f.speaker],name:f.speaker,text:f.text||silence[f.status]||"未发言",
    silent:f.status!=="spoken",badge:f.index+(f.index.startsWith("W")?" · 主持":branch.first===f.index?" · 首次回应关键异议":"")
  }));
}

function savedPlan(plan:SavedPlan):Plan{
  const concerns=Object.entries(plan.violations).flatMap(([name,keys])=>keys.map(k=>{
    const statements:Record<string,string>={
      max_cost:"人均不得超过 200 币",min_quality:"至少需要二档",
      any_tags:name==="胡桃"?"缺少拍照或夜游":"缺少古迹或品茶",
      forbid_tags:name==="钟离"?"行程不能太赶":"避开潮湿或泥泞的场地"
    };
    return name+" · "+(statements[k]??"硬条件未满足");
  }));
  return {parts:plan.parts,cost:plan.cost,concerns};
}

export const initialPlan=(scene:Archive)=>savedPlan(scene.initial);
export function archiveDecision(scene:Archive,arm:Arm):Decision{
  const r=scene.arms[arm].result,plan=savedPlan(r);
  return {plan,yes:r.yes,valid:r.valid_votes,total:5,passed:r.feasible&&r.legal,issues:plan.concerns,
    warning:!r.legal?"未提交有效的菜单组合":r.fallback?"使用了备用提案":""};
}
export function gameDecision(report:Council):Decision{
  const p=report.final_plan;
  const issues=report.votes.filter(v=>v.issue).map(v=>v.name+" · "+v.issue);
  return {plan:{parts:[p.spot_label,p.budget_label,p.activity_label],cost:p.per_person_cost,concerns:issues},
    yes:report.votes.filter(v=>v.model_approve).length,valid:report.votes.filter(v=>!v.degraded).length,
    total:4,passed:report.metrics.macro_pass,issues,
    warning:[report.total_degraded?report.total_degraded+" 次调用降级，本轮不作为有效结论。":"",
      report.metrics.proposal_fallback?"原提案未通过校验，展示备用方案。":""].join("")};
}

export async function archive<T>(path:string,signal:AbortSignal):Promise<T>{
  const response=await fetch("/api/harbor/council/archive"+path,{signal});
  if(!response.ok)throw new Error("读取公开存档失败");
  return response.json();
}

// A single POST owns the generation. Never retry a paid turn on transport failure.
export async function readDiscussion(token:string,data:Record<string,string>,controller:AbortController,
                                      receive:(e:Update)=>void){
  const id=crypto.randomUUID(),url="/api/harbor/"+token+"/council";
  const {signal}=controller;
  const cancel=()=>{void fetch(url+"/"+id,{method:"DELETE",keepalive:true}).catch(()=>{})};
  signal.addEventListener("abort",cancel,{once:true});
  let timer=0;
  function deadline(){
    clearTimeout(timer);
    timer=window.setTimeout(()=>controller.abort("timeout"),24000);
  }
  try{
    deadline();
    const response=await fetch(url,{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({...data,request_id:id}),signal});
    if(!response.ok||!response.body){
      const error=await response.json().catch(()=>null);
      throw new Error(typeof error?.detail==="string"?error.detail:"讨论没有开始，请重试。");
    }
    const reader=response.body.pipeThrough(new TextDecoderStream()).getReader();
    let tail="";
    while(!signal.aborted){
      const {done,value}=await reader.read();
      if(done)throw new Error("连接中断，未收到最终表决。");
      deadline();
      const lines=(tail+value).split("\n");
      tail=lines.pop()!;
      for(const line of lines){
        if(!line||signal.aborted)continue;
        const event=JSON.parse(line) as Update;
        if(event.kind==="error")throw new Error(event.message);
        receive(event);
        if(event.kind==="result")return;
      }
    }
  }finally{
    signal.removeEventListener("abort",cancel);
    clearTimeout(timer);
  }
}
