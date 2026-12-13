import { memo, useEffect, useLayoutEffect, useRef, useState } from "react";
import type { Council } from "../types";
import { Icon } from "../Icon";
import { archiveDecision, gameDecision, initialPlan, modes, names, portrait, roster, situations,
  type Arm, type Decision, type Line, type Plan, type Shot } from "./meeting";
import { direct, useReplay, type Replay } from "./useReplay";
import { useDiscussion } from "./useDiscussion";
import "./room.css";

function Tape({replay:r}:{replay:Replay}){
  const disabled=!r.scene;
  return <div className="tape">
    <div className="time-track">
      <small>{r.finished?"表决":String(r.index+1).padStart(2,"0")+" / "+r.end}</small>
      <input type="range" aria-label="回放进度" value={r.index} disabled={disabled}
        min={0} max={r.end} onChange={e=>r.jump(Number(e.target.value))}/>
      <select aria-label="回放速度" value={r.rate} onChange={e=>r.speed(Number(e.target.value))}>
        {[.5,1,1.5,2,4].map(n=><option key={n} value={n}>{n}×</option>)}
      </select>
    </div>
    <div className="tape-buttons">
      <button disabled={disabled} onClick={r.restart} aria-label="重播">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
          <path d="M5 9a8 8 0 1 1 0 6M4 3v7h7"/></svg>重播</button>
      <button disabled={disabled||r.index===0} aria-label="上一条" onClick={()=>r.jump(r.index-1)}>
        <svg width="18" height="18" viewBox="0 0 18 18" fill="currentColor"><path d="M2 3h2v12H2zm13 0v12L5 9z"/></svg>
      </button>
      <button disabled={disabled} className="play-disc" onClick={r.toggle} aria-label={r.playing?"暂停":"播放"}>
        <svg width="17" height="17" viewBox="0 0 16 16" fill="currentColor">
          <path d={r.playing?"M2 1h4v14H2zm8 0h4v14h-4z":"M3 1v14L15 8z"}/></svg>{r.playing?"暂停":"播放"}
      </button>
      <button disabled={disabled||r.finished} aria-label="下一条" onClick={()=>r.jump(r.index+1)}>
        <svg width="18" height="18" viewBox="0 0 18 18" fill="currentColor"><path d="M14 3h2v12h-2zM3 3v12l10-6z"/></svg>
      </button>
      <button disabled={disabled||r.finished} onClick={()=>r.jump(r.end)} aria-label="跳至表决">跳至表决<Icon name="arrow" size={15}/></button>
    </div>
  </div>;
}

function ArchivePicker({replay:r}:{replay:Replay}){
  return <div className="archive-picker">
    <select title="第二轮公开存档" aria-label="选择场次" value={r.id} onChange={e=>r.choose(e.target.value)}>
      {r.list.map(item=><option key={item.id} value={item.id}>{item.id}　{item.title}</option>)}
    </select>
    <div className="branch-tabs">{(Object.keys(r.arms) as Arm[]).map(k=>
      <button key={k} aria-label={k+" "+r.arms[k]} aria-pressed={k===r.arm} onClick={()=>r.change(k)}>
        {k}<span>{r.arms[k]}</span><em>{k==="M0"?"无":r.arms[k].slice(0,2)}</em></button>)}</div>
  </div>;
}

function Verdict({value:d}:{value:Decision}){
  const agree=d.yes===d.total;
  return <div className="verdict decision" aria-live="polite">
    <div className="vote-stamps" aria-hidden="true">{Array.from({length:d.total},(_,i)=>
      <i key={i} className={i<d.yes?"yes":i<d.valid?"nay":"missing"} style={{animationDelay:i*.115+"s"}}>
        {i<d.yes?"✓":i<d.valid?"×":"–"}</i>)}
    </div>
    <div className="readings">
      <b data-ok={agree}>{d.yes}/{d.total} 票赞成 · {agree?"全票通过":"未获全票"}</b>
      <b data-ok={d.passed}>{d.passed?"硬条件全部满足":"硬条件未满足"}</b>
    </div>
    {d.valid!==d.total&&<small>收到 {d.valid} 张有效票，缺票不计入赞成。</small>}
    <strong>{d.plan.parts[0]} · {d.plan.parts[2]}　{d.plan.cost} 币</strong>
    {d.issues.map(issue=><p key={issue}>{issue}</p>)}
    {d.warning&&<small>{d.warning}</small>}
  </div>;
}

function Proposal({plan,final,history}:{plan?:Plan;final:boolean;history:boolean}){
  return <div className="agenda-box">
    <div><small>{final?"最终方案":history?"初案 · 待表决":"当前提案"}</small>
      {plan&&<b>人均 {plan.cost} 币</b>}</div>
    {plan?<><h3>{plan.parts[0]} · {plan.parts[2]}</h3>
      <p>{plan.parts[1]}{plan.cost>Number(plan.parts[1]?.match(/\d+/)?.[0])?"，总价含附加费":""}</p>
      {plan.concerns.length>0?
        <div className="objections"><b>{final?"未满足":"待解决"}</b>　{plan.concerns.join("　")}</div>:
        <div className="no-conflict">{final?"硬条件全部满足":"当前提案暂无已确认的冲突"}</div>}
    </>:<><h3>周末出游计划</h3><p>讨论地点、活动和每人花费。</p></>}
  </div>;
}

function Report({report:r,busy,review}:{report:Council;busy:boolean;review:()=>void}){
  return <>
    <div className="vote-summary">表决记录 · {r.votes.filter(v=>v.approve).length}/4 票有效赞成</div>
    {r.votes.map(v=><div className="vote" key={v.name}><b>{v.name} · {v.degraded?"未收到":v.approve?"赞成":v.model_approve?"核验未通过":"反对"}</b>
      <span>{v.reason}</span></div>)}
    <p className="score">{modes[r.moderator_mode]} · {situations[r.context]} · 种子 {r.seed}<br/>
      主持干预 {r.metrics.moderator_interventions} 次　发言熵 {r.metrics.participation_entropy}　候选 {r.metrics.candidate_count} 组</p>
    {r.suggestion&&<div className="revision">
      <small>按公开条件另拟 · 保留首轮选票</small>
      <h3>{r.suggestion.spot_label} · {r.suggestion.activity_label} · {r.suggestion.per_person_cost} 币</h3>
      {r.review?<><b>{r.review.passed?"复议通过":"复议未通过"}</b>
        {r.review.votes.map(v=><div className="vote" key={v.name}>
          <b>{v.name} · {v.approve?"赞成":"未通过"}</b><span>{v.reason}</span></div>)}</>:
        <button className="cta" onClick={review} disabled={busy}>{r.provider==="mock"?"请四位旅客复议":"复议 · 另计 4 次调用"}</button>}
    </div>}
  </>;
}

function Speech({line,focus}:{line:Line;focus:boolean}){
  return <article data-focus={focus} className={"speech"+(line.silent?" quiet":"")+(line.actor==="pompom"?" host":"")}>
    {line.actor?<img src={portrait(line.actor)} alt=""/>:<i><Icon name="log" size={17}/></i>}
    <div><div><b>{line.name}</b><small>{line.badge}</small></div><p>{line.text}</p></div>
  </article>;
}

interface Props {
  token:string;mock:boolean;report:Council|null;save:(value:Council|null)=>void;
  close:()=>void;compose:(shot:Shot|undefined)=>void;
}

export const Room=memo(function Room({token,mock,report,save,close,compose}:Props){
  const [history,showHistory]=useState(direct);
  const frame=useRef<HTMLDivElement>(null);
  const log=useRef<HTMLDivElement>(null);
  const [follow,setFollow]=useState(true);
  const live=useDiscussion(token,report,save);
  const replay=useReplay(history);
  const {scene,arm}=replay;
  const host=history?arm!=="M0":live.mode!=="none";
  const rows=history?replay.rows:live.rows;
  const decision=history?(scene&&replay.finished?archiveDecision(scene,arm):null):report?gameDecision(report):null;
  const ballot=!history&&!!live.running&&(!!live.count||live.running==="reconsider"||rows.at(-1)?.badge==="提交终案");
  const line=decision||ballot?undefined:rows.at(-1);
  const actor=line&&!line.silent?line.actor:"";
  const plan=decision?.plan??(history?(scene?initialPlan(scene):undefined):live.plan);
  const key=history?replay.id+arm:report?.round_id??"game";
  const posted=scene?.posts.find(p=>p.index===scene.target);
  const responded=history&&scene&&rows.some(row=>row.key===scene.arms[arm].first);
  const [open,setOpen]=useState(false);

  useLayoutEffect(()=>{
    compose({frame:frame.current!,five:history,host,actor});
  },[compose,history,host,actor]);
  useLayoutEffect(()=>()=>compose(undefined),[compose]);
  useLayoutEffect(()=>{setFollow(true);setOpen(false)},[key]);
  useLayoutEffect(()=>{
    const list=log.current;
    if(list&&follow)list.scrollTop=list.scrollHeight;
  },[follow,rows.length,key,!!decision,report?.review]);
  useEffect(()=>{
    const resize=()=>{if(follow&&log.current)log.current.scrollTop=log.current.scrollHeight};
    window.addEventListener("resize",resize);
    return ()=>window.removeEventListener("resize",resize);
  },[follow]);
  useEffect(()=>{
    if(!history)return;
    function press(e:KeyboardEvent){
      if(e.target instanceof HTMLSelectElement||e.target instanceof HTMLInputElement||e.altKey||e.metaKey||e.ctrlKey)return;
      if(e.code==="Space"&&!(e.target instanceof HTMLButtonElement)){e.preventDefault();replay.toggle()}
      if(e.code==="ArrowRight")replay.jump(replay.index+1);
      if(e.code==="ArrowLeft")replay.jump(replay.index-1);
    }
    window.addEventListener("keydown",press);
    return ()=>window.removeEventListener("keydown",press);
  },[history,replay]);

  return <section className="council-room council" role="dialog" aria-label="海风圆桌" aria-modal="true" data-history={history}>
    <div className="meeting-bar">
      <h2><Icon name="people" size={25}/>海风圆桌</h2>
      <div className="meeting-tabs">
        <button aria-pressed={!history} onClick={()=>showHistory(false)}>实时讨论 <span>· 四席</span></button>
        <button disabled={!!live.running} aria-pressed={history} onClick={()=>showHistory(true)}>历史回放 <span>· 五席</span></button>
      </div>
      <button className="exit-meeting" aria-label="退出圆桌" onClick={close}><Icon name="close"/><span>返回小镇</span></button>
    </div>
    <div className="meeting-stage">
      {history?<ArchivePicker replay={replay}/>:<div className="live-label">
        <i className={live.running?"broadcast":""}/>{mock?"离线模拟":"实时讨论"}　·　{live.running==="reconsider"?"复议中":live.running?"正在讨论":report?"表决结束":"等待开场"}
      </div>}
      <div className="meeting-frame" ref={frame}>
        {actor&&line&&<div className="balloon" key={key+line.key} data-speaker={actor}>
          <b>{line.name}</b><span>{line.text}</span>
        </div>}
        {ballot?<div className="collecting"><strong>{live.running==="reconsider"?"备选方案复议":"独立表决"}　{live.count} / 4</strong>
          <div>{[1,2,3,4].map(n=><i key={n} data-in={n<=live.count}/>)}</div></div>:
          decision&&<Verdict key={key} value={decision}/>}
        {history&&replay.failed&&<button className="load-error" onClick={replay.retry}>无法载入存档 · 重试</button>}
        {!history&&live.error&&<p className="load-error" role="status">{live.error}</p>}
      </div>
      <div className="meeting-bottom">
        <div className="seat-strip">{roster(history,host).map(id=>
          <div key={id} data-actor={id} data-speaking={actor===id}><img src={portrait(id)} alt=""/>
            <b>{names[id]}</b>{id==="pompom"&&<small>主持</small>}</div>)}</div>
        {history?<Tape replay={replay}/>:<>
          <div className="select-row">
            <select disabled={!!live.running} value={live.mode} aria-label="主持方式" onChange={e=>live.setMode(e.target.value)}>
              {Object.entries(modes).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select>
            <select disabled={!!live.running} value={live.context} aria-label="消息情境" onChange={e=>live.setContext(e.target.value)}>
              {Object.entries(situations).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select>
            {live.running?<button className="cta" onClick={live.cancel}>取消{live.running==="reconsider"?"复议":"讨论"}</button>:
              <button className="cta" onClick={()=>live.run("council")}>{report?"重新讨论":"开始讨论"}</button>}
          </div>
          <small>{mock?"离线模拟 · 不消耗 API":"本轮 "+(live.mode==="policy"?17:15)+" 次模型调用，计入总预算"}　·　10 次旅客发言，4 张选票</small>
        </>}
      </div>
    </div>
    <aside className="minutes">
      <div className="minutes-title"><Icon name="talk" size={19}/><b>公开发言</b>
        <small>{history?"C18 第二轮 · 五席":"游戏圆桌 · 四席"}</small></div>
      <Proposal plan={plan} final={!!decision} history={history}/>
      <div className="log-book" ref={log} role="log" aria-label="圆桌记录"
        onScroll={e=>{const el=e.currentTarget;setFollow(el.scrollHeight-el.clientHeight-el.scrollTop<28)}}>
        {history&&scene&&<div className="bulletin">
          <button onClick={()=>setOpen(!open)} aria-expanded={open}>现场公告与游客留言 <span>{open?"收起":"查看"}</span></button>
          {open&&<><p>{scene.notice}</p>{scene.posts.map(p=><p key={p.index}>{p.index} · {p.speaker}　{p.text}</p>)}</>}
          {posted&&<p><b>{posted.index} · {responded?"已获回应":"关键异议"}</b>　{posted.text}</p>}
          {scene.fault&&<p>本组存档包含请求或主持故障。</p>}
        </div>}
        {!history&&!rows.length&&<div className="empty-minutes"><Icon name="wave" size={29}/>
          <p>{live.running?"等待第一条发言…":"四位旅客已入座"}</p>
          <small>{host?"帕姆负责主持，不参与投票。":"本场由四位旅客自由讨论。"}</small></div>}
        {rows.map((row,i)=><Speech key={key+row.key} line={row} focus={i===rows.length-1&&!decision}/>)}
        {!history&&report&&<Report report={report} busy={!!live.running} review={()=>live.run("reconsider")}/>}
        {history&&decision&&<p className="vote-summary">表决结束 · 公开记录仅含合计票数</p>}
      </div>
      {!follow&&<button className="latest" onClick={()=>setFollow(true)}>回到最新 ↓</button>}
      <footer>{history?"公开存档 · 零模型调用":"讨论仅生成方案，不扣款或执行行程"}{host&&"　·　帕姆无投票权"}</footer>
    </aside>
  </section>;
});
