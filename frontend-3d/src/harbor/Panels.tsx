import { useRef, useState, useEffect, type FormEvent } from "react";
import { Chart } from "./Chart";
import { Comparisons } from "./Comparisons";
import { Icon } from "./Icon";
import { label, providerLabel, rankers, roles } from "./types";
import type { Act, HarborMap, State, Reply, FieldAction } from "./types";

export type Panel = "book" | "map" | "lab" | "bag";
const titles={book:"委托手帐",map:"风帆港地图",lab:"小镇观察室",bag:"随身背包"};
const decisions:Record<string,string>={
  none:"未执行动作",chat:"交谈",point_at:"指路",follow_player:"同行",arrived:"共同到达",end_walk:"结束同行",
  buy:"购买",history:"核对经历",investigate:"调查",sample:"采样",analyze:"代测",borrow:"外借",return:"归还",
  escort:"陪测",guarantee:"签发担保",trial:"现场试用",revoke:"撤回担保",measure:"测量",player:"散步",
  unconfirmed_transaction:"缺少交易确认",unconfirmed_walk:"同行尚未成立",premature_arrival:"仍在途中",
  unconfirmed_visit:"没有相符的到场凭据",declined_walk:"口头拒绝同行",
  shared_receipt:"共同经历",commitment:"未结约定",commitment_result:"约定结果",fulfilled:"已履约",
  plot:"剧情线索",relay:"转述",notice:"有效通知",lore:"角色往事"
};
const decisionLabel=(key:string)=>decisions[key]??key;
const prompts:Record<string,string[]>={
  pompom:["我是谁？","我想去睡觉","奇物演示在哪里举办？","探测仪试用担保怎么办？"],
  hutao:["你帽子是谁送的？","海边集合在哪里？"],
  herta:["你认识阮梅吗？","可以借我探测仪吗？","能帮我调查码头异响吗？","上次你借过我探测仪吗？"],
  nicole:["你喜欢什么？","你在做什么？"],
  zhongli:["你喜欢什么茶？","客运码头怎么走？"],
  aventurine:["你在忙什么？","你喜欢什么？"],
  bangboo:["冰美式多少钱？"]
};
const avatar=(id:string)=>"/3d/ui/avatars/"+id+".svg";
interface Props {map:HarborMap; state:State; act:Act; busy:boolean; go:(id:string)=>void}

// The server supplies the current options. Navigation never confirms a transaction.
async function confirmField(act:Act, action:FieldAction, close?:()=>void) {
  const result=await act(action.kind,{target:action.token});
  if(result&&action.kind==="escort")close?.();
}

function Investigation({state,map,go,act,busy,close}:Props&{close:()=>void}) {
  const bag=state.inventory;
  const stops=["pier","herta","pompom"];
  return <section className="investigation">
    <div className="verdict">
      <small>海潮调查　/　{bag.result?"已结案":"可随时办理"}</small>
      <h3>{bag.result?"码头异响报告":"码头浮标为什么在响？"}</h3>
      {bag.result&&<p>{bag.result}</p>}
      <p>{bag.summary}</p>
    </div>
    {stops.map(id=>{
      const actions=bag.actions.filter(a=>a.target===id);
      if(!actions.length)return null;
      const nearby=state.nearest.includes(id)||(id==="pier"&&state.here==="pier");
      return <div className="field-stop" key={id}>
        <div className="row">
          <b>{label(map,state,id)}</b>
          <button disabled={busy} onClick={()=>go(id)}>{nearby?"走近一点":"前往"} →</button>
        </div>
        {actions.map(a=><div className="field-action" key={a.kind}>
          <button disabled={!a.enabled||busy} onClick={()=>void confirmField(act,a,close)}>{a.label}</button>
          <small>{a.reason||"可以当面确认"}</small>
        </div>)}
      </div>
    })}
    {state.companion?.id==="herta"&&state.companion.target==="pier"&&!bag.result&&
      <button className="cta" disabled={busy} onClick={()=>go("pier")}>一起前往客运码头 →</button>}
    {!bag.result&&<p className="muted">同一次调查只出一份报告。只有确认借用会把探测仪放入背包。询问条件不会办理手续。</p>}
  </section>;
}

export function Chat({map,state,act,busy,go}:Props) {
  const p=state.people.find(r=>r.id===state.chat)!;
  const [draft,setDraft]=useState("");
  const [conversation,setConversation]=useState<{me:string;answer:Reply}[]>([]);
  const history=useRef<HTMLDivElement>(null);
  const input=useRef<HTMLInputElement>(null);
  const last=conversation.at(-1)?.answer;
  useEffect(()=>{if(history.current) history.current.scrollTop=history.current.scrollHeight},[conversation,busy]);
  async function ask(text:string){
    if(busy||!text.trim())return;
    const result=await act("talk",{target:p.id,message:text.trim()});
    if(result?.reply){
      setConversation(prev=>[...prev.slice(-15),{me:text.trim(),answer:result.reply!}]);
      setDraft("");
    }
    input.current?.focus();
  }
  const end=()=>void act("focus",{target:""});
  const submit=(ev:FormEvent)=>{ev.preventDefault();void ask(draft)};
  const target=last?.target??"";
  const places=target in map.landmarks;
  return <section className="paper conversation" aria-label="居民对话">
    <div className="row">
      <img src={avatar(p.id)} alt="" className="face"/>
      <h2>{p.name}</h2><small>{roles[p.id]}</small>
      <button onClick={end} className="close" aria-label="结束交谈"><Icon name="close"/></button>
    </div>
    <div ref={history} className="history" aria-live="polite">
      {!conversation.length&&<p className="muted">你走到{p.name}身边，准备聊些什么？</p>}
      {conversation.map(({me,answer},i)=><div key={i}>
        <p className="me">{me}</p><p className="answer">{answer.speech}</p>
        {answer.degraded&&<small>本次未收到有效模型答复，已使用本地提示。请重试。</small>}
      </div>)}
      {busy&&<p className="muted">正在回应…</p>}
    </div>
    <div className="suggest">
      {places&&<button className="accent" onClick={()=>go(target)}>前往{label(map,state,target)} →</button>}
      {p.id==="bangboo"&&<button className="accent" disabled={busy} onClick={()=>act("buy")}>确认购买 · 30 币</button>}
      {state.inventory.actions.filter(a=>a.target===p.id&&a.enabled&&
        (!last?.allowed||last.allowed.includes(a.kind)||a.kind==="return")).map(a=>
        <button className="accent" key={a.kind} disabled={busy} onClick={()=>void confirmField(act,a)}>
          {last?.suggested===a.kind?"推荐 · ":""}{a.label}</button>)}
      {state.street?.lines.some(l=>l.speaker===p.id||l.listener===p.id)&&
        <button className="accent" disabled={busy} onClick={()=>ask("你刚才和谁聊了什么？")}>你刚才和谁聊了什么？</button>}
      {prompts[p.id].map(text=><button key={text} onClick={()=>ask(text)} disabled={busy}>{text}</button>)}
      {p.id!=="bangboo"&&<>
        <button onClick={()=>ask("陪我走走吧")} disabled={busy}>陪我走走</button>
        <button onClick={()=>ask("带我去海星喷泉")} disabled={busy}>带我去海星喷泉</button>
      </>}
    </div>
    <form className="compose" onSubmit={submit}>
      <input autoFocus ref={input} maxLength={300} placeholder={"和"+p.name+"说点什么…"}
        value={draft} onChange={e=>setDraft(e.target.value)} aria-label="对话内容"/>
      <button disabled={busy||!draft.trim()} aria-label="发送"><Icon name="send"/></button>
    </form>
    <div className="row meta"><span title={last?.model||state.model}>
      {last?.degraded?"本地提示":p.id==="bangboo"||last?.provider==="scripted"?"本地规则":providerLabel(state)}
      {last&&!last.degraded&&" · 召回 "+last.sources.length+" 条记忆"}
      {last?.model&&last.latency_ms!==undefined&&" · "+(last.latency_ms/1000).toFixed(1)+" 秒"}</span>
      <button onClick={end}>{state.companion?.id===p.id?"出发吧":"结束交谈"} <kbd>Esc</kbd></button></div>
  </section>
}

function Street({state,map,act,go,busy}:Props){
  const info=state.street;
  if(!info)return null;
  const latest=info.lines.at(-1);
  return <section className="street">
    <div className="row">
      <h3>街头闲聊</h3>
      <select aria-label="自主交流频率" value={info.frequency} disabled={busy}
        onChange={e=>void act("frequency",{frequency:e.target.value})}>
        <option value="normal">标准 · 至少隔 90 秒</option>
        <option value="slow">低频 · 至少隔 180 秒</option>
        <option value="off">暂停闲聊与新规划</option>
      </select>
    </div>
    <p className="muted">同一对居民至少隔 5 分钟。切到后台、两分钟无操作或与居民交谈时暂停。</p>
    {info.lines.map(l=><p key={l.witness+l.speaker}><small>{l.time}　{label(map,state,l.speaker)} → {label(map,state,l.listener)}</small>
      <br/>{l.speech}</p>)}
    {latest?<><p className="muted">说话的人记下原话，听到的人记为转述。去问问他们还记得什么。</p>
      <div className="suggest">{[latest.speaker,latest.listener].map(id=>
        <button key={id} onClick={()=>go(id)}>找{label(map,state,id)} →</button>)}</div></>:
      <p>{info.frequency==="off"?"本局已关闭街头闲聊。":"还没有人聊起来。居民会先走到彼此身边。"}</p>}
    {info.plans&&<details>
      <summary>居民的下一站 · 模型规划 {info.plan_calls} / {info.max_plans} 次</summary>
      <p className="muted">规划与闲聊共用下方额度，暂停后不再发起新请求。
        {state.ranker==="adaptive"||state.ranker==="hybrid"
          ?"每人每天可根据两处亲历安排一次两站出行。标有“按本地日程”的安排不占模型额度。"
          :"居民会回顾亲自去过的地方，再决定空闲时去哪。"}</p>
      {info.plans.map((event,i)=><p key={i}><small>{event.time}　{event.text}</small>
        {event.summary&&<><br/>{event.summary} <small>· {event.evidence?.length} 条亲历</small></>}</p>)}
    </details>}
    <small>全镇用量 {info.calls} / {info.max_calls} 次 · 预估 ${info.spent.toFixed(5)} / ${info.cap}
      {info.limited?" · 已暂停，保留玩家预算":""}</small>
  </section>;
}

function Lab({state,map,reset,act,busy,go}:Props&{reset:(r:string,s:number)=>void}){
  const [rank,setRank]=useState(state.ranker);
  const [seed,setSeed]=useState(state.quest.seed);
  return <>
    <p>六位居民各自保留故事、私聊和收到的消息。开新一局会重置本次试玩的全部进度。</p>
    <p className="muted">本局检索　{rankers[state.ranker]}
      {state.ranker==="hybrid"&&state.embedding==="dense"&&"（本地语义向量）"}
      {state.ranker==="hybrid"&&state.embedding==="sparse"&&"（已降级为词频检索）"}
      {"　·　回答　"}{providerLabel(state)}</p>
    {state.budget&&<p className="muted">{state.model}　服务启动后共调用 {state.budget.external_calls} 次，
      预估已用 ${state.budget.estimated_usd.toFixed(5)} / ${state.budget.max_usd}。刷新或开新局共用这笔预算。</p>}
    <Street state={state} map={map} act={act} go={go} busy={busy}/>
    <div className="select-row">
      <label>记忆检索<select value={rank} onChange={e=>setRank(e.target.value)}>{Object.entries(rankers).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label>
      <label>任务种子<input type="number" min={0} max={999999} value={seed} onChange={e=>setSeed(Number(e.target.value))}/></label>
      <button className="cta" disabled={!Number.isInteger(seed)||seed<0||seed>999999} onClick={()=>reset(rank,seed)}>开新一局</button>
    </div>
    {rank==="hybrid"&&<p className="muted">居民保留核心身份和人物关系，结合对话上下文查找往事与本局经历。</p>}
    {rank==="adaptive"&&<p className="muted">相关性 55% · 重要性 30% · 保留度 15%。相关的剧情、有效通知和未结约定优先。此模式也启用个人目标及对话核对。</p>}
    <details className="harbor-decisions">
      <summary>最近的对话和行动 · {state.decisions.length} 条</summary>
      {!state.decisions.length&&<p>与居民交谈或去办理调查，回来查看用到的证据。</p>}
      {[...state.decisions].reverse().map(d=><article key={d.id}>
        <small>{d.id}　·　{d.tick} tick</small>
        <b>{label(map,state,d.who)}　{label(map,state,decisionLabel(d.purpose))} → {decisionLabel(d.action)}</b>
        <p>{decisionLabel(d.reason)}{d.repeats>0?" · 重复请求 "+d.repeats+" 次":""}</p>
        {d.candidates.length>0&&<small>可确认　{d.candidates.map(decisionLabel).join(" / ")}</small>}
        {d.core_ids&&<small>常驻背景　{d.core_ids.join(" / ")}</small>}
        {d.matches.map(m=><small key={m.id}>
          {m.id} · {m.source} · {m.route?decisionLabel(m.route)+" 优先 · ":""}得分 {m.score}
          {m.relevance!==undefined&&<><br/>相关 {m.relevance}
            {m.importance!==undefined&&<> · 重要 {m.importance} · 保留 {m.retention} · 冷却 ×{m.cooldown}</>}
            {m.bm25!==undefined&&<> · BM25 {m.bm25}</>}
            {m.semantic!==undefined&&<> · 语义 {m.semantic}</>}
            {m.context&&" · 结合前文"}</>}
        </small>)}
        {!d.matches.length&&d.sources.length>0&&<small>已读取　{d.sources.join(" / ")}</small>}
        {d.used.length>0&&<small>采用的依据　{d.used.join(" / ")}</small>}
        {d.receipt&&<small>回执　{d.receipt}</small>}
        <small>读取 {d.read_ms} · 生成 {d.model_ms} · 核对 {d.check_ms} ms<br/>
          {d.tokens} tokens　·　${d.usd.toFixed(6)}</small>
      </article>)}
    </details>
    <Comparisons map={map} state={state}/>
    <h3>最近发生的事</h3>
    <div className="events">{[...state.log].reverse().map((e,i)=><p key={i}><small>{e.time}</small>　{e.text}</p>)}</div>
    <p className="muted">试玩记录不计入课程成绩。</p>
    <div className="meta">地图 {map.sha256.slice(0,10)}　<a href="/3d/credits/harbor/sources.json" target="_blank" rel="noopener">开源清单 ↗</a></div>
  </>;
}
export function Sheet({panel,close,reset,map,state,go,busy,act}:Props&{
  panel:Panel;close:()=>void;reset:(r:string,s:number)=>void;
}){
  return <div className="shade" onMouseDown={e=>{if(e.target===e.currentTarget)close()}}>
    <section role="dialog" aria-modal="true" aria-label={titles[panel]} className={"paper sheet "+panel}>
      <div className="row"><small>星海假日　/　风帆港</small><button aria-label="关闭" className="close" onClick={close}><Icon name="close"/></button></div>
      <h2>{titles[panel]}</h2>
      {panel==="book"&&<>
        <p>委托不限时，随时可以切换。本局进度跨天保留。</p>
        {state.quests.map((q,i)=><button key={q.id} className={"quest-select"+(state.quest.id===q.id?" selected":"")}
          onClick={async()=>{if(await act("quest",{target:q.id}))close()}}>
            <span>0{i+1}</span><div><b>{q.title}</b><p>{["核对演示地点，带回现场签到章。","循着邮戳，找到寄信的旅客。","取得三名旅客的签收，回去复命。"][i]}</p></div>
            <small>{q.done?"已完成":state.quest.id===q.id?"追踪中":"追踪"}</small>
        </button>)}
        <p className="muted">后两项回执可用于信用借用。也可以直接调查码头异响，按 B 打开背包随时查看。</p>
        <Investigation {...{state,map,go,act,busy,close}}/>
      </>}
      {panel==="map"&&<>
        <p>点地标或居民自动步行，按 WASD 接管。橙色标志指向当前的委托人。</p>
        <Chart map={map} state={state} go={go}/>
        {state.rest&&<button className="quest-select" disabled={busy} onClick={()=>{
          close(); void act("sit",state.rest?.phase==="idle"?{target:state.rest.id}:{});
        }}><b>{state.rest.phase==="idle"?"去最近的座位休息":state.rest.phase==="seated"?"起身":"取消找座位"}</b>
          <small>{state.rest.label} · {Math.round(state.rest.distance)} 米</small></button>}
        <div className="residents">{state.people.map(p=><button key={p.id} onClick={()=>go(p.id)} title={p.activity}>
          <img src={avatar(p.id)} alt=""/><span>{p.name}</span></button>)}</div>
      </>}
      {panel==="bag"&&<>
        <p>余额 <b>{state.inventory.coins} 币</b>　冰美式 × {state.inventory.coffee}</p>
        <b>探测仪 · {state.inventory.borrowed?"在背包中":"未持有"}</b>
        <Investigation {...{state,map,go,act,busy,close}}/>
        <button className="quest-select" onClick={()=>go("bangboo")}><b>奇物摊 · 冰美式 30 币</b><span>去看看 →</span></button>
      </>}
      {panel==="lab"&&<Lab state={state} map={map} reset={reset} act={act} busy={busy} go={go}/>}
    </section></div>;
}
