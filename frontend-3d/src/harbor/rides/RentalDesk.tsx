import { useState } from "react";
import { Icon } from "../Icon";
import type { Act, HarborMap, Ride, State } from "../types";

function Print({boat}:{boat:boolean}){
  return <svg viewBox="0 0 200 76" aria-hidden="true" className="rental-print" fill="none"
      stroke="currentColor" strokeWidth="2.3" strokeLinejoin="round" strokeLinecap="round">
    <circle cx={boat?131:60} cy="27" r="22" stroke="none" fill="#f1c679"/>
    {boat?<g>
      <path fill="#faf0d7" d="M17 30Q77 40 183 23L163 48Q115 63 44 54Z"/>
      <path fill="currentColor" d="M24 37Q105 44 178 30L172 38Q121 51 32 46Z"/>
      <path d="M109 15L71 56M72 55L68 64L55 71L56 64L69 53Z" fill="#fdf4df"/>
      <path d="M20 61h32m32 2h50m-34 5h17m30-11h28M38 22l20-6m-11-1 12-4"/>
    </g>:<g>
      <path d="M24 64h151M7 43h24m-11-8h23m-8-8h12"/>
      <path d="M30 52V34h18L61 21l14 3 14 14h16l9-13h14l9 10 29 5 12 13-8 2H47Z" fill="#fdf3de"/>
      <path d="M35 37h28l22 7h26l11-6 46 6 7 7H34Z" fill="currentColor"/>
      <path d="M110 38l-8-13m-6 3 12-7M40 34V19M30 18h23"/>
      {[58,144].map(x=><g key={x}><circle cx={x} cy="50" r="14" fill="#fcf2db"/>
        <circle cx={x} cy="50" r="8" strokeWidth="4"/><circle cx={x} cy="50" r="2" fill="currentColor"/></g>)}
    </g>}
  </svg>
}

export function RentalDesk({map,state,act,busy,close}:{
  map:HarborMap;state:State;act:Act;busy:boolean;close:()=>void;
}){
  const [guest,invite]=useState("");
  const pickup=state.parked?.find(vehicle=>vehicle.ready);
  const [site,pick]=useState(pickup?.site ?? (state.here==="cafe"?"cafe":"agency"));
  const boat=site!=="agency";
  const nearby=pickup?.site===site;
  const warning=state.companion?"请先结束步行同行。":state.rest&&state.rest.phase!=="idle"?"请先从座位起身。":"";
  const reserve=async()=>{if(await act("ride",{guest,target:site}))close()};
  return <div className="rental-scrim" onMouseDown={e=>{if(e.target===e.currentTarget)close()}}>
    <section className="rental-desk paper" role="dialog" aria-modal="true" aria-label="车船租借">
      <div className="row"><small>PORTO　/　风帆港</small>
        <button aria-label="关闭租借" onClick={close}>关闭　×</button></div>
      <h2>前往车船停靠点</h2>
      <div className="rental-options">{[false,true].map(sea=>
        <button key={String(sea)} aria-pressed={boat===sea} onClick={()=>pick(sea?"pier":"agency")}>
          <Print boat={sea}/><strong>{sea?"双人划艇":"双人卡丁车"}</strong>
          <small>{sea?"客运码头 ⇄ 露台茶座":"万事屋门口 · 出生点"}</small>
        </button>)}</div>
      {boat&&<div className="rental-line"><b>出发点</b>{["pier","cafe"].map(k=>
        <button key={k} aria-pressed={site===k} onClick={()=>pick(k)}>{map.landmarks[k].name}</button>)}</div>}
      <label className="rental-line"><b>同行者</b>
        <select aria-label="邀请同行者" value={guest} onChange={e=>invite(e.target.value)}>
          <option value="">独自出发</option>
          {state.people.map(p=><option key={p.id} value={p.id}>邀请{p.name}</option>)}
        </select></label>
      <p>{warning||`${guest?"和同行者会合后":nearby?"已在出发点":"到达后"}，按 R ${boat?"登艇":"上车"}。`}</p>
      <button className="rental-go" disabled={!!warning||busy} onClick={reserve}>
        {nearby?(guest?"邀请同行者":"准备出发"):"自动寻路至"+map.landmarks[site].name}<Icon name="arrow"/></button>
    </section>
  </div>
}

// Distances here guide the eye only. Boarding, collisions and arrival use server state.
function Compass({ride,state}:{ride:Ride;state:State}){
  const {x,z,yaw}=state.player;
  const {path}=ride;
  const s=Math.sin(yaw),c=Math.cos(yaw);
  const plot=([u,v]:number[])=>[60+((v-z)*s-(u-x)*c)*2.25,76-((u-x)*s+(v-z)*c)*2.25];
  const [gx,gz]=plot(path[path.length-1]);
  return <svg className="helm-compass" viewBox="0 0 120 120" aria-label="随行路线图">
    <circle cx="60" cy="60" r="57" fill="#0d303ce8" stroke="#edd49d" strokeWidth="1"/>
    <clipPath id="helm-circle"><circle cx="60" cy="60" r="53"/></clipPath>
    <g clipPath="url(#helm-circle)">
      <circle cx="60" cy="76" r="37" fill="none" stroke="#ffffff35" strokeDasharray="2 4"/>
      <polyline points={path.map(p=>plot(p).join(",")).join(" ")} stroke="#ffc679" strokeWidth="4" fill="none" strokeLinejoin="round"/>
      <circle cx={gx} cy={gz} r="5" fill="#e77246" stroke="#fff2cf" strokeWidth="2"/>
      <path d="M60 65L68 85 60 81 52 85Z" fill="#f8ffff" stroke="#10575d" strokeWidth="1.5"/>
    </g>
  </svg>
}

export function RentalHud({ride:r,state,map,act,busy}:{
  ride:Ride;state:State;map:HarborMap;act:Act;busy:boolean;
}){
  const boat=r.mode==="boat";
  const [quiet,mute]=useState(false);
  const guest=state.people.find(p=>p.id===r.guest)?.name;
  const site=map.landmarks[r.site].name;
  const enabled=r.active?Math.abs(r.speed)<=.48&&(!boat||!!r.dock):r.ready&&!r.waiting;
  const action=r.active?(boat?"上岸":"下车"):(boat?"登艇":"上车");
  const next=!r.active&&!r.ready&&!state.destination;
  const status=r.busy_deck?"通道有人 · 可按 X 返回":r.crossing?(r.crossing==="exit"?"正在上岸":"正在登艇"):!r.active?(!r.ready?"前往"+site:r.waiting?"等"+guest+"会合":"可以出发了")
    :r.blocked?"前方受阻 · 倒退后转向":boat&&r.dock?map.landmarks[r.dock].name+" · 可停靠"
    :r.brake?"制动中":Math.abs(r.slip)>.16?"漂移中":r.speed<-.05?"倒退中":r.arrived?"已抵达 · 自由探索":
      "推荐路线 · "+map.landmarks[r.destination].name;
  return <>
    <section className="helm">
      {r.active&&<Compass ride={r} state={state}/>}
      <div><small>{boat?"双人划艇":"双人卡丁车"}　/　{guest||"独自出发"}</small>
        <div className="helm-stat">{r.active?<><strong>{Math.round(Math.abs(r.speed)*3.6)}</strong> km/h　{Math.round(r.metres)} m</>:site}</div>
        <b>{status}</b></div>
    </section>
    {r.active&&<aside className="helm-nav">
      {r.notice&&!r.relayed&&!r.arrived&&<button className="helm-mail" disabled={busy} onClick={()=>act("relay_ride",
        {trip:r.id,target:r.guest,ticket:r.notice})}>
        <span><b>{r.guest==="herta"?"科研工坊":"大黑塔"} · 私信</b>带仪器箱从侧门卸货，别走正门。</span>
        <strong><kbd>Y</kbd> {guest?"转告"+guest:"标出侧门"}</strong>
      </button>}
      <button className="helm-guide" onClick={()=>mute(v=>!v)} title="点击切换领航提示">
        <b>{guest||"导航"}</b>{quiet?"恢复领航提示":r.cue}<small>{quiet?"＋":"−"}</small>
      </button>
    </aside>}
    <div className="helm-dock">
      {!r.crossing&&<button className="helm-primary" disabled={busy||(!next&&!enabled)} onClick={()=>next?
        act("navigate",{target:r.site}):act(r.active?"leave_ride":"board",{trip:r.id})}>
        <kbd>{next?"T":"R"}</kbd>{next?"继续寻路":action}</button>}
      <button disabled={busy} onClick={()=>act("cancel_ride",{trip:r.id})}><kbd>X</kbd>{r.active||r.crossing?"返回起点":"取消行程"}</button>
    </div>
    <section className="helm-keys">{r.active?<><span>{boat?"W 划桨 · 按住连划 · S 倒划":"W 加速 · S 倒车"}</span>
      <span>A / D 转向</span><span>空格 制动</span>{!boat&&<span>Shift 漂移</span>}
      <span>鼠标环顾 · V 回正</span><span>Alt 光标</span></>:<span>{r.crossing?"沿跳板通行":`沿街前往出发点 · 到达后按 R ${action}`}</span>}</section>
  </>
}
