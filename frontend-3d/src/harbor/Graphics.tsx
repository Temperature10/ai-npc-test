import { useEffect, useLayoutEffect, useMemo, useState } from "react";
import { useFrame, useThree } from "@react-three/fiber";
import { Quaternion, Vector3 } from "three";
import { FrameWindow, ResolutionPolicy, dprLimit, parsePreferences, preferenceKey, profiles,
  type Preferences, type Quality, type Reading } from "./quality";
import { Icon } from "./Icon";
import "./graphics.css";

export function useGraphics() {
  const [prefs,update]=useState(()=>{
    try {return parsePreferences(localStorage.getItem(preferenceKey))}
    catch {return parsePreferences(null)}
  });
  function change(value:Preferences) {
    update(value);
    try {localStorage.setItem(preferenceKey,JSON.stringify(value))}
    catch { /* The change is still active in this tab. */ }
  }
  return {prefs,change};
}

export function GraphicsPanel({prefs,change,close}:ReturnType<typeof useGraphics>&{close:()=>void}) {
  return <div className="shade" onMouseDown={e=>{if(e.target===e.currentTarget)close()}}>
    <section role="dialog" aria-modal="true" aria-label="画面设置" className="paper sheet graphics-sheet">
      <div className="row"><small>星海假日　/　风帆港</small>
        <button className="close" aria-label="关闭" onClick={close}><Icon name="close"/></button></div>
      <h2>画面设置</h2>
      <div className="presets" role="group" aria-label="画质">
        {(Object.keys(profiles) as Quality[]).map(q=>
          <button key={q} aria-pressed={prefs.quality===q} autoFocus={prefs.quality===q}
            onClick={()=>change({...prefs,quality:q})}>{profiles[q].label}</button>)}
      </div>
      <p>{{smooth:"采用轻量角色模型，减少远景细节。",balanced:"走近时显示精细角色，适合日常探索。",
        high:"扩大精细角色显示范围，保留更多远景细节。"}[prefs.quality]}
        3D 画面最多约 {profiles[prefs.quality].pixels/10_000} 万像素，随帧率自动调整。</p>
      <label className="metrics-option">
        <span>显示性能数据<small>每秒统计帧耗时，超过 25 毫秒计为慢帧</small></span>
        <input type="checkbox" checked={prefs.monitor} onChange={e=>change({...prefs,monitor:e.target.checked})}/>
      </label>
      <button className="cta" onClick={close}>返回游戏 <kbd>P</kbd></button>
    </section>
  </div>;
}

export function initialDpr(quality:Quality) {
  return dprLimit(quality,innerWidth,innerHeight,window.devicePixelRatio);
}

export function Resolution({quality,adjust,report}:{quality:Quality;adjust:(dpr:number)=>void;
  report?:(data:Reading)=>void}) {
  const size=useThree(s=>s.size);
  const meter=useMemo(()=>({
    stats:new FrameWindow(), policy:new ResolutionPolicy(), eye:new Vector3(), rot:new Quaternion(),
    limit:0, moving:false, skip:true, warmup:1.5
  }),[]);
  useLayoutEffect(()=>{
    const resize=()=>{
      meter.limit=dprLimit(quality,size.width,size.height,window.devicePixelRatio);
      meter.policy.reset();
      meter.stats.reset();
      meter.skip=true;
      meter.warmup=1.5;
      adjust(meter.limit);
    };
    resize();
    window.addEventListener("resize",resize);
    return ()=>window.removeEventListener("resize",resize);
  },[meter,adjust,size.width,size.height,quality]);
  useEffect(()=>{
    const reset=()=>{
      meter.stats.reset();meter.policy.reset();meter.skip=true;
    };
    document.addEventListener("visibilitychange",reset);
    return ()=>document.removeEventListener("visibilitychange",reset);
  },[meter]);
  useFrame(({viewport,camera,gl,scene},dt)=>{
    if(!scene.userData.harborReady)return;
    if(document.hidden || meter.skip){meter.skip=false;return}
    if(meter.warmup>0){
      meter.warmup-=Math.min(dt,.1);
      return;
    }
    if(camera.position.distanceToSquared(meter.eye)>.0025 ||
       Math.abs(meter.rot.dot(camera.quaternion))<.99999)meter.moving=true;
    const sample=meter.stats.add(dt*1000);
    if(!sample)return;
    if(report)report({...sample,width:gl.domElement.width,height:gl.domElement.height});
    const next=meter.policy.next(viewport.dpr,meter.limit,sample,meter.moving);
    if(next!==viewport.dpr)adjust(next);
    meter.eye.copy(camera.position);meter.rot.copy(camera.quaternion);
    meter.moving=false;
  });
  return null;
}

export function FrameBadge({sample}:{sample:Reading|null}) {
  return <div className="frame-badge" aria-label="游戏性能">
    {sample ? <><b>{Math.round(sample.fps)} FPS</b>
      <span>P95 {sample.p95.toFixed(1)} ms</span><span>慢帧 {sample.slow}</span>
      <span>{sample.width} × {sample.height}</span></> : "测量帧率中…"}
  </div>;
}
