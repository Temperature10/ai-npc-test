import { useEffect } from "react";
import { command } from "../network";

// Camera orbit remains on useGameControls. Travel keys are vehicle-relative.
export function useHelm(token:string, trip:string|undefined, paused:boolean) {
  useEffect(()=>{
    if(!trip)return;
    const held=new Set<string>();
    const accepts=["KeyW","KeyA","KeyS","KeyD","ShiftLeft","ShiftRight","Space"];
    let sending=false, queued=false, disposed=false;
    async function send(){
      if(sending){queued=true;return}
      sending=true;
      const has=(key:string)=>Number(held.has(key));
      try{
        await command(token,"drive",{
          trip, dx:has("KeyD")-has("KeyA"), dz:has("KeyW")-has("KeyS"),
          sprint:!!(has("ShiftLeft")||has("ShiftRight")), brake:held.has("Space")
        });
      }catch{ /* The heartbeat retries a held input. The server times out a lost keyup. */ }
      finally{
        sending=false;
        if(queued&&!disposed){queued=false;void send()}
      }
    }
    const stop=()=>{
      held.clear();
      void command(token,"stop",{trip}).catch(()=>{});
    };
    if(paused){stop();return}
    function down(e:KeyboardEvent){
      if(e.key==="Escape"||e.key==="Alt"){if(!e.repeat)stop();return}
      if(e.ctrlKey||e.altKey||e.metaKey||!accepts.includes(e.code))return;
      e.preventDefault();
      if(!e.repeat&&!held.has(e.code)){held.add(e.code);void send()}
    }
    function up(e:KeyboardEvent){if(held.delete(e.code))void send()}
    function hidden(){if(document.hidden)stop()}
    window.addEventListener("keydown",down);
    window.addEventListener("keyup",up);
    window.addEventListener("blur",stop);
    document.addEventListener("visibilitychange",hidden);
    const beat=window.setInterval(()=>{if(held.size)void send()},200);
    return ()=>{
      disposed=true;
      window.clearInterval(beat);
      window.removeEventListener("keydown",down);
      window.removeEventListener("keyup",up);
      window.removeEventListener("blur",stop);
      document.removeEventListener("visibilitychange",hidden);
    };
  },[token,trip,paused]);
}
