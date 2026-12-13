import { useEffect, useMemo, useRef, useState } from "react";
import { drawChart } from "./Chart";
import type { HarborMap, State } from "./types";
import { label } from "./types";

type Arm = "script" | "static" | "retrieval";
type Protocol = "matched" | "course";
interface RecordLine {
  arm:Arm;protocol:Protocol;speech:string;target:string;path:string;arrival:boolean;evidence:string;count:number;
}
interface Trial {
  seed:number;case:string;leg:number;who:string;start:string;source:string;question:string;variants:RecordLine[];
}
interface Bundle {
  trials:Trial[];seeds:number[];map:string;
  summary:Record<Protocol,Record<Arm,{journeys_passed:number;journeys:number}>>;
  external:Record<string,{recall_at_3:number}>;resident:Record<string,{passed:number;probes:number}>;
  c18:Record<string,{success:number}>;
}
const cases:Record<string,string>={shop:"找商店",unchanged:"原址不变",delivered:"通知已送达",undelivered:"通知在路上",
  reordered:"旧通知迟到",referral:"向主办人问路",postcard:"明信片",chain:"沿岸接力"};
const arms:Record<Arm,string>={script:"脚本",static:"静态简报",retrieval:"状态检索"};
const step:Record<string,[number,number]>={E:[1,0],W:[-1,0],N:[0,-1],S:[0,1]};
const pct=(n:number)=>(n*100).toFixed(1)+"%";

function Route({map,trial,choice}:{map:HarborMap;trial:Trial;choice:RecordLine}){
  const base=useMemo(()=>drawChart(map),[map]);
  const ref=useRef<HTMLCanvasElement>(null);
  const [progress,set]=useState(100);
  useEffect(()=>{
    const c=ref.current!,g=c.getContext("2d")!;
    const [left,top]=map.bounds;
    g.setTransform(1,0,0,1,0,0);
    g.drawImage(base,0,0);
    g.scale(4,4);g.translate(-left,-top);
    let {x,z}=map.landmarks[trial.start];
    function point(fill:string,r:number){
      g.fillStyle=fill;g.strokeStyle="#fff";g.lineWidth=2;
      g.beginPath();g.arc(x,z,r,0,2*Math.PI);g.fill();g.stroke();
    }
    point("#174c4b",6);
    g.beginPath();g.moveTo(x,z);
    const segment=choice.path.slice(0,Math.round(choice.path.length*progress/100));
    for(const direction of segment){const [dx,dz]=step[direction];x+=dx;z+=dz;g.lineTo(x,z)}
    g.strokeStyle="#df602d";g.lineWidth=3.2;g.lineJoin="round";g.stroke();
    point(choice.arrival?"#187568":"#bd4522",5);
  },[base,map,trial,choice,progress]);
  return <div className="trace-map">
    <canvas ref={ref} width={base.width} height={base.height} aria-label="记录的实际路径"/>
    <input aria-label="回放进度" type="range" value={progress} min={0} max={100} onChange={e=>set(Number(e.target.value))}/>
    <b>{map.landmarks[trial.start].name} → {map.landmarks[choice.target]?.name??"未指路"}</b>
    <span>{Math.round(choice.path.length*progress/100)} / {choice.path.length} 米</span>
  </div>
}

function Trials({data,state,map}:{data:Bundle;state:State;map:HarborMap}){
  const [seed,changeSeed]=useState(42);
  const [protocol,changeMode]=useState<Protocol>("matched");
  const [arm,changeArm]=useState<Arm>("retrieval");
  const [name,changeName]=useState("delivered/0");
  const all=data.trials.filter(r=>r.seed===seed);
  const trial=all.find(r=>r.case+"/"+r.leg===name)??all[0];
  const options=trial.variants.filter(r=>r.protocol===protocol);
  const selected=options.find(r=>r.arm===arm)!;
  const score=data.summary[protocol];
  const find=(id:string)=>label(map,state,id);
  return <>
    <p className="muted">离线开发样例 · 只读回放，与本局进度分开。三组都扮演同一位居民。</p>
    <div className="select-row">
      <select aria-label="对照方式" value={protocol} onChange={e=>changeMode(e.target.value as Protocol)}>
        <option value="matched">同材料对照</option><option value="course">课程读取方式</option>
      </select>
      <select aria-label="回放种子" value={seed} onChange={e=>changeSeed(Number(e.target.value))}>
        {data.seeds.map(s=><option key={s} value={s}>种子 {s}</option>)}
      </select>
      <select aria-label="回放任务" value={name} onChange={e=>changeName(e.target.value)}>
        {all.map(r=><option key={r.case+r.leg} value={r.case+"/"+r.leg}>{cases[r.case]}
          {["chain","postcard","referral"].includes(r.case)?" · 第 "+(r.leg+1)+" 站":""}</option>)}
      </select>
    </div>
    <h3>问{find(trial.who)}　{trial.question}</h3>
    <p className="muted">{protocol==="matched"?"三组收到同一份可见证据。":"三组领到相同事实，只有检索组读取动态通知。"}事实池 {trial.source}</p>
    <div className="trip-comparison">
      <div>{options.map(r=><button key={r.arm} className={"trace-option"+(arm===r.arm?" chosen":"")}
        onClick={()=>changeArm(r.arm)} aria-pressed={arm===r.arm}>
        <b>{arms[r.arm]}<i>{r.arrival?"到达":"未到达"}</i></b>
        <span>{r.speech}</span><small>动态证据 {r.count} 条 · {r.evidence}</small>
      </button>)}</div>
      <Route map={map} trial={trial} choice={selected}/>
    </div>
    <p>全部路线通过数　{options.map(r=>arms[r.arm]+" "+score[r.arm].journeys_passed+"/"+score[r.arm].journeys).join("　")}</p>
    <p className="muted">点选回复查看该组路径。拖动滑块按距离回放。通知未送达时，按旧地址指路仍记为未到达。</p>
    <details><summary>个体记忆与圆桌</summary>
      <p>LongMemEval 更新题 · 支持会话 Recall@3</p>
      <p>原版 {pct(data.external.town.recall_at_3)}　Smallville 适配 {pct(data.external.smallville.recall_at_3)}　新近优先 {pct(data.external.recent.recall_at_3)}</p>
      <p>本地六人检查 · 新近优先 {data.resident.recent.passed}/{data.resident.recent.probes}。角色自然度需另行盲评。</p>
      <p>圆桌可行且全票通过　无主持 {pct(data.c18.none.success)}　规则 {pct(data.c18.rule.success)}　策略 {pct(data.c18.policy.success)}</p>
      <p className="muted">这里使用离线替身。在线模型的推理和主持质量仍待验证。</p>
    </details>
  </>;
}

export function Comparisons({map,state}:{map:HarborMap;state:State}){
  const [data,load]=useState<Bundle>();
  const [error,setError]=useState(false);
  useEffect(()=>{
    const ctrl=new AbortController();
    fetch("/api/harbor/development",{signal:ctrl.signal}).then(r=>r.json()).then(d=>{
      if(d.map!==map.sha256||!d.trials?.length)throw new Error();
      load(d);
    }).catch(()=>{if(!ctrl.signal.aborted)setError(true)});
    return ()=>ctrl.abort();
  },[map]);
  return <details className="comparisons"><summary>打开三组对照回放</summary>
    {data?<Trials data={data} state={state} map={map}/>:<p>{error?"暂无对应版本的开发回放。":"正在载入…"}</p>}
  </details>;
}
