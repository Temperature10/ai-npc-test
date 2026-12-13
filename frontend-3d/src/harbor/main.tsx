import { createRoot } from "react-dom/client";
import { useCallback, useEffect, useRef, useState } from "react";
import { useGameControls } from "../useGameControls";
import { Scene } from "./Scene";
import { GraphicsPanel, useGraphics } from "./Graphics";
import { Chart } from "./Chart";
import { Chat, Sheet, type Panel } from "./Panels";
import { Icon } from "./Icon";
import { command, loadMap, start } from "./network";
import { ActorTrack, type Motion } from "./motion";
import type { Act, HarborMap, State, Session, Council } from "./types";
import { label, providerLabel } from "./types";
import "./style.css";
import { RentalDesk, RentalHud } from "./rides/RentalDesk";
import { useHelm } from "./rides/useHelm";
import "./rides/rentals.css";
import { Room } from "./council/Room";
import { direct } from "./council/useReplay";
import type { Shot } from "./council/meeting";

const gameTitle = "海滨假日";
const townName = "Baia di Flora";

const links = [
  ["book","log","委托","J"], ["bag","bag","背包","B"], ["council","people","圆桌","G"], ["lab","lab","观察室","L"]
] as const;

function Game({map,session,reset}:{map:HarborMap;session:Session;reset:(ranker:string,seed:number)=>void}){
  const [state,setState]=useState(session.state);
  const [ready,display]=useState(false);
  const onReady=useCallback(()=>display(true),[]);
  const [panel,setPanel]=useState<Panel|"graphics"|"rental"|"council"|null>(direct?"council":null);
  const [shot,compose]=useState<Shot>();
  const atTable=panel==="council";
  const closeTable=useCallback(()=>setPanel(null),[]);
  const seated=useRef(atTable);
  const refreshVisibility=useRef<()=>void>();
  useEffect(()=>{seated.current=atTable;refreshVisibility.current?.()},[atTable]);
  const graphics=useGraphics();
  const [busy,setBusy]=useState(false);
  const [offline,setOffline]=useState(false);
  const [note,setNote]=useState("");
  const [selected,pick]=useState("");
  const [report,setReport]=useState<Council|null>(null);
  const pending=useRef(false);
  const zoom=useRef(6.4);
  const lastBoom=useRef(6.4);
  const [scenery,setScenery]=useState(false);
  const [folded,fold]=useState(false);
  const timer=useRef(0);
  const {token}=session;
  const notify=useCallback((text:string)=>{
    setNote(text);window.clearTimeout(timer.current);
    timer.current=window.setTimeout(()=>setNote(""),4300);
  },[]);
  const [player]=useState(()=>new ActorTrack(session.state.player,session.state.motion_tick,performance.now(),50));
  const accept=useCallback((s:State|Motion)=>{
    player.push(s.player,s.motion_tick,performance.now(),s.sequence);
    // Fast position-only packets bypass React completely. Only full snapshots
    // rerender the HUD, quest, radar and residents.
    if("kind" in s)return;
    setState(last=>s.sequence<last.sequence||
      (s.sequence===last.sequence&&s.motion_tick<last.motion_tick)?last:s);
  },[player]);
  useEffect(()=>{
    let alive=true,retry=0,socket:WebSocket;
    function visibility(){
      if(alive&&socket.readyState===WebSocket.OPEN)
        socket.send(JSON.stringify({kind:"visibility",visible:!document.hidden&&!seated.current}));
    }
    function connect(){
      const protocol=location.protocol==="https:"?"wss":"ws";
      socket=new WebSocket(protocol+"://"+location.host+"/ws/harbor/"+token);
      socket.onopen=()=>{visibility();setOffline(false)};
      socket.onmessage=ev=>{if(alive)accept(JSON.parse(ev.data))};
      socket.onclose=()=>{
        if(alive){setOffline(true);retry=window.setTimeout(connect,1800)}
      };
    }
    connect();
    refreshVisibility.current=visibility;
    document.addEventListener("visibilitychange",visibility);
    return ()=>{alive=false;document.removeEventListener("visibilitychange",visibility);
      socket.close();clearTimeout(retry);clearTimeout(timer.current)};
  },[accept,token]);
  const ride=state.ride;
  const driving=!!ride?.active;
  const onboard=driving||!!ride?.crossing;
  const move=useCallback(async(dx:number,dz:number,sprint:boolean)=>{
    if(onboard)return;
    const {state:s}=await command(token,"move",{dx,dz,sprint});
    // Steering can send 25 acknowledgements per second. Leave HUD updates
    // to the next full world snapshot and consume just the authoritative pose.
    player.push(s.player,s.motion_tick,performance.now(),s.sequence);
  },[onboard,player,token]);
  const act:Act=useCallback(async(kind,data={})=>{
    if(pending.current)return null;
    pending.current=true;setBusy(true);
    try{
      const result=await command(token,kind,data);
      accept(result.state);
      if(result.text)notify(result.text);
      return result;
    }catch(e){
      notify(e instanceof Error?e.message:"暂时连不上港口，请重试。");
      return null;
    }finally{pending.current=false;setBusy(false)}
  },[accept,notify,token]);
  const isTalking=Boolean(state.chat);
  useEffect(()=>{if(panel||isTalking)setNote("")},[panel,isTalking]);
  const controls=useGameControls("follow", !ready||Boolean(panel)||isTalking||offline, move, {yaw:1.27,pitch:.135}, "harbor");
  useHelm(token,driving?ride?.id:undefined,!!panel||offline||!ready);
  const pickup=state.parked?.find(vehicle=>vehicle.ready);
  const boardNearby=()=>{
    if(pickup)void act("board",{target:pickup.site});
  };
  const focusedTrip=useRef("");
  useEffect(()=>{
    if(!ride?.ready||onboard||state.destination||focusedTrip.current===ride.id)return;
    // Frame the meeting point once on arrival, then leave the camera to the player.
    focusedTrip.current=ride.id;
    const [x,z]=ride.path[0];
    controls.view.current.yaw=Math.atan2(x-state.player.x,state.player.z-z)-.32;
    controls.view.current.pitch=.25;
  },[ride,onboard,state.destination,state.player,controls.view]);
  const quest=state.quest;
  const focusId=[selected,quest.npc].find(id=>state.nearest.includes(id))??state.nearest[0];
  const cycle=()=>pick(state.nearest[(state.nearest.indexOf(focusId)+1)%state.nearest.length]);
  const friend=state.companion;
  const rest=state.rest;
  const sit=()=>void act("sit",rest?.phase==="idle"?{target:rest.id}:{});
  const go=(target:string)=>{setPanel(null);pick(target);void act("navigate",{target})};
  const interact=()=>{
    if(quest.done){setPanel("book");return}
    if(quest.ready){void act("interact");return}
    if(state.destination){void act("stop");return}
    if(notice&&!quest.place){void act("notice");return}
    go(quest.npc||quest.place||"pompom");
  };
  const openChat=()=>{if(focusId)void act("focus",{target:focusId});else notify("走到居民身边再打招呼吧。")};
  useEffect(()=>{
    const press=(ev:KeyboardEvent)=>{
      if(!ready||ev.repeat||ev.isComposing||ev.altKey||ev.metaKey||ev.ctrlKey)return;
      if(ev.key==="Escape"){
        if(panel)setPanel(null);
        else if(isTalking)void act("focus",{target:""});
        else if(scenery)setScenery(false);
        else if(state.destination)void act("stop");
        return;
      }
      if(ev.code==="KeyP"&&!isTalking&&(!panel||panel==="graphics")){
        setPanel(panel?null:"graphics");return;
      }
      if(isTalking||panel||busy||offline||ev.target instanceof HTMLInputElement)return;
      if(ev.code==="KeyH"){setScenery(v=>!v);return}
      if(ride){
        if(ev.code==="KeyT"&&!onboard&&!ride.ready)void act("navigate",{target:ride.site});
        if(ev.code==="KeyR"&&!ride.crossing&&ride.ready)
          void act(ride.active?"leave_ride":"board",{trip:ride.id});
        if(ev.code==="KeyY"&&ride.notice&&!ride.relayed&&!ride.arrived)
          void act("relay_ride",{trip:ride.id,target:ride.guest,ticket:ride.notice});
        if(ev.code==="KeyX")void act("cancel_ride",{trip:ride.id});
        if(ev.code==="KeyV"&&driving){
          controls.view.current.yaw=0;controls.view.current.pitch=.32;zoom.current=6.4;
        }
        return;
      }
      if(ev.code==="KeyT"){setPanel("rental");return}
      if(ev.code==="KeyV"){
        if(zoom.current<1)zoom.current=lastBoom.current;
        else {lastBoom.current=Math.max(3,zoom.current);zoom.current=.7}
        return;
      }
      if(ev.code==="KeyE")openChat();
      if(ev.code==="KeyR"){
        if(pickup)boardNearby();
        else if(rest)sit();
      }
      if(ev.code==="KeyQ"&&state.nearest.length>1)cycle();
      if(ev.code==="KeyF")interact();
      if(ev.code==="KeyM"||ev.code==="Tab"){ev.preventDefault();setPanel("map")}
      if(ev.code==="KeyN"&&!state.delivered)void act("notice");
      for(const [key,,,shortcut] of links)if(ev.code==="Key"+shortcut)setPanel(key);
    };
    window.addEventListener("keydown",press);
    return ()=>window.removeEventListener("keydown",press);
  });
  const destination=label(map,state,state.destination);
  const name=(id:string)=>label(map,state,id);
  const hidden=panel||isTalking||scenery;
  const destinationLabel=state.destination?"暂停前往"+destination:"前往"+name(quest.npc||quest.place||"pompom");
  const notice=!state.delivered&&quest.id==="explore"&&quest.stage===1;
  const stepLabel=quest.done?"查看其他委托":quest.ready?
    (!quest.npc?"核对现场":quest.stage===quest.total-1?"提交回执":quest.stage===0?"询问"+name(quest.npc):"办理签收"):
    notice&&!quest.place&&!state.destination?"签收工坊来信":destinationLabel;
  return <main className={!ready?"game arriving":scenery&&!panel&&!isTalking?"game scenery":"game"}>
    {!ready&&<Arrival/>}
    <div className="viewport" ref={controls.surface} onWheel={ev=>{
      zoom.current=Math.min(12,Math.max(.7,zoom.current+ev.deltaY*.005));
    }}><Scene onReady={onReady} state={state} player={player} map={map} angles={controls.view} zoom={zoom}
        shot={shot} quality={graphics.prefs.quality} monitor={graphics.prefs.monitor&&!hidden}/></div>
    {!hidden&&ride&&<RentalHud ride={ride} state={state} map={map} act={act} busy={busy}/>}
    {!hidden&&!ride&&<>
      <header className="header">
        <section className="wordmark"><span className="seal"><Icon name="sail" size={25}/></span>
          <div className="game-title"><small>{townName}</small><strong>{gameTitle}</strong></div>
          <div className="time"><Icon name="sun" size={16}/>{state.clock}<small>DAY {String(state.day).padStart(2,"0")}</small></div>
        </section>
        <nav><button onClick={()=>setPanel("rental")} title="车船租借 · T" aria-label="车船">
          <Icon name="sail"/><span>车船</span></button>{links.map(([key,icon,text,shortcut])=><button key={key} onClick={()=>setPanel(key)} title={text+" · "+shortcut}
          aria-label={text}><Icon name={icon}/><span>{text}</span></button>)}
          <button onClick={()=>setPanel("graphics")} title="画面设置 · P" aria-label="画面设置">
            <Icon name="display"/></button></nav>
      </header>
      <section className={folded?"paper task folded":"paper task"}>
        <button className="row task-toggle" onClick={()=>fold(f=>!f)} aria-expanded={!folded}
            aria-label={folded?"展开港口委托":"收起港口委托"}>
          <small><Icon name="compass" size={16}/>港口委托</small><span className="steps">
          {Array.from({length:quest.total},(_,i)=><i key={i} className={i<quest.stage?"checked":i===quest.stage?"now":""}/>)}
        </span><Icon name="arrow" size={14}/></button>
        <h1>{quest.title}</h1><p>{quest.stage===0?quest.brief:quest.hint}</p>
        {notice&&<button className="envelope" onClick={()=>act("notice")}><Icon name="bell" size={17}/>工坊来信 · 让帕姆签收<kbd>N</kbd></button>}
        <button className="cta" onClick={interact} disabled={busy} id="quest-action">
          <kbd>F</kbd>{stepLabel}<Icon name="arrow" size={17}/></button>
        {state.destination&&<div className="progress">前往{destination} · 约 {state.route.length*2} 米</div>}
      </section>
      {friend&&<button className="companion" onClick={()=>act("end_walk")}>
        {name(friend.id)} · {friend.waiting?"正在等你":friend.target?"带路中":"同行中"}　结束同行 ×</button>}
      <button className="radar" aria-label="地图" title="打开地图 · M" onClick={()=>setPanel("map")}>
        <Chart map={map} state={state} small/><b>N</b>
        <span><Icon name="pin" size={14}/>{name(state.here)||"港口街巷"} <kbd>M</kbd></span>
      </button>
      {focusId&&<button className="interact" onClick={openChat}><kbd>E</kbd>与{name(focusId)}交谈 <Icon name="talk" size={18}/></button>}
      {state.nearest.length>1&&<button className="switch-person" onClick={cycle}>Q　换一位居民</button>}
      {pickup&&<button className="seat-action pickup-action" onClick={boardNearby} disabled={busy}>
        <kbd>R</kbd>{pickup.mode==="boat"?"登上划艇":"上卡丁车"}<small>T 邀请同行</small></button>}
      {!pickup&&rest&&(rest.phase!=="idle"||rest.distance<=6)&&<button className="seat-action" onClick={sit}
        disabled={busy||rest.phase==="rise"||rest.phase==="exit"}><kbd>R</kbd>
        {rest.phase==="idle"?"坐下":rest.phase==="seated"?"起身":rest.phase==="rise"||rest.phase==="exit"?"正在起身":"取消前往"}
        <small>{rest.label}</small></button>}
      <section className="keyline"><span>WASD 移动</span><span>Shift 快跑</span><span>
        {controls.capture==="free"?"点击画面后移动鼠标环顾":controls.capture==="alt"?"松开 Alt 继续":"鼠标环顾 · 按住 Alt 显示鼠标"}</span><span>滚轮缩放</span>
        {!pickup&&rest&&<span>R 找座位 / 起身</span>}<span>T 车船寻路</span><span>V 切换视角</span><span>H 隐藏界面</span></section>
    </>}
    {isTalking&&<Chat key={state.chat} act={act} busy={busy} state={state} map={map} go={go}/>}
    {panel==="graphics"&&<GraphicsPanel {...graphics} close={()=>setPanel(null)}/>}
    {panel==="rental"&&<RentalDesk map={map} state={state} act={act} busy={busy} close={()=>setPanel(null)}/>}
    {atTable&&ready&&<Room token={token} mock={state.provider==="mock"} save={setReport}
      report={report} compose={compose} close={closeTable}/>}
    {panel&&panel!=="graphics"&&panel!=="rental"&&panel!=="council"&&<Sheet panel={panel} map={map} act={act} busy={busy} go={go}
      state={state} close={()=>setPanel(null)} reset={reset}/>}
    {(note||offline)&&<div className="toast" role="status">{offline?"连接中断，正在重连。若服务已重启，请刷新网页。":note}</div>}
    <aside className="credit"><strong title={state.model}>{providerLabel(state)}</strong>　·　<a href="https://www.openstreetmap.org/copyright"
      target="_blank" rel="noreferrer">© OpenStreetMap contributors · ODbL</a></aside>
  </main>
}

function Arrival(){
  return <section className="arrival" role="status">
    <div className="arrival-mark"><Icon name="sail" size={43}/></div>
    <small>{townName}</small>
    <h1>{gameTitle}</h1><div className="tide-line"/><span>正在驶入港湾</span>
  </section>;
}

function App(){
  const [map,setMap]=useState<HarborMap>();
  const [session,setSession]=useState<Session>();
  const [error,setError]=useState("");
  const reset=useCallback(async(ranker:string,seed:number)=>{
    try{
      setError(""); const s=await start(ranker,seed);
      setSession(s);
    }catch(err){setError(String(err))}
  },[]);
  useEffect(()=>{
    void loadMap().then(setMap).catch(err=>setError(String(err)));void reset("hybrid",42);
  },[reset]);
  if(error)return <section className="splash">连接失败 · {error}<button onClick={()=>location.reload()}>重试</button></section>;
  if(!map||!session)return <Arrival/>;
  return <Game key={session.token} session={session} map={map} reset={reset}/>;
}
createRoot(document.getElementById("root")!).render(<App/>);
