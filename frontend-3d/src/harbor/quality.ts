// Limits apply to the WebGL drawing buffer, not the DOM, HUD or map canvas.
export const profiles = {
  smooth:   {label:"流畅", pixels:1_000_000, maxDpr:1.1, detail: .74, animation:14},
  balanced: {label:"均衡", pixels:1_500_000, maxDpr:1.4, detail: 1,   animation:20},
  high:     {label:"高清", pixels:2_800_000, maxDpr:1.7, detail: 1.3, animation:30},
} as const;
export type Quality = keyof typeof profiles;
export interface Preferences {quality:Quality; monitor:boolean}
export const preferenceKey = "starsea.harbor.graphics.v1";

export function parsePreferences(value:string|null):Preferences {
  try {
    const data = JSON.parse(value ?? "null");
    if (typeof data?.quality==="string" && Object.hasOwn(profiles,data.quality))
      return {quality:data.quality, monitor:data.monitor===true};
  } catch { /* An old setting must never prevent the game from loading. */ }
  return {quality:"balanced",monitor:false};
}

export function dprLimit(quality:Quality,width:number,height:number,device:number) {
  const profile=profiles[quality];
  const limit=Math.min(device || 1,profile.maxDpr,Math.sqrt(profile.pixels / Math.max(1,width*height)));
  // Stable tenth steps avoid reallocating the framebuffer for every resize pixel.
  // Keep the budget even on a 4K monitor, where a 0.75 minimum overshoots it.
  return limit<.5 ? limit : Math.floor(limit*10)/10;
}

// Reflection and shadow passes render extra views. Cut their cost with the
// first resolution reduction, before sacrificing more pixels in the main view.
export function sceneQuality(requested:Quality, dpr:number, limit:number):Quality {
  if(dpr>=limit*.97)return requested;
  return requested==="high" && dpr>=limit*.8 ? "balanced" : "smooth";
}

// Adaptive resolution can reduce scenery after one long frame. Keep the
// near pair in detail during that change instead of unloading and decoding
// both rigs after each recovery. A deliberate Smooth selection stays light.
export function portraitDistance(requested:Quality, effective:Quality) {
  if(requested==="smooth")return 0;
  if(effective==="smooth")return 7.6;
  return effective==="high" ? 13 : 8.5;
}

export interface FrameSample {
  fps:number; p95:number; max:number; slow:number; frames:number;
}
export interface Reading extends FrameSample {width:number; height:number}

// Measure actual render intervals. Sorting happens once per second, never per frame.
export class FrameWindow {
  private gaps:number[]=[];
  private elapsed=0;
  reset() {this.gaps.length=0;this.elapsed=0}
  add(ms:number):FrameSample|undefined {
    if(!Number.isFinite(ms)||ms<=0)return;
    this.elapsed+=ms;
    this.gaps.push(ms);
    if(this.elapsed<1000)return;
    const sorted=this.gaps.sort((a,b)=>a-b), n=sorted.length;
    let slow=0;
    for(let i=n-1;i>=0&&sorted[i]>25;i--)slow++;
    const result={fps:n*1000/this.elapsed,p95:sorted[Math.ceil(n*.95)-1],
      max:sorted[n-1],slow,frames:n};
    this.reset();
    return result;
  }
}

// Degrade quickly on sustained overload. A single isolated stall blocks a
// quality increase but does not itself trigger a costly buffer reallocation.
export class ResolutionPolicy {
  private clean=0;
  private pressure=0;
  private cooldown=0;
  reset() {this.clean=this.pressure=this.cooldown=0}
  next(dpr:number,limit:number,s:FrameSample,moving:boolean) {
    if(dpr>limit)return limit;
    const severe=s.fps<45 || s.slow>=5 || s.p95>34;
    const strained=severe || s.fps<54 || s.p95>23 || s.slow>=2;
    this.pressure=strained?this.pressure+1:0;
    this.clean=!moving && s.fps>=58 && s.slow===0 && s.p95<20 ? this.clean+1:0;
    if(this.cooldown>0){this.cooldown--;return dpr}
    const floor=limit*.65;
    if((severe || this.pressure>=2) && dpr>floor) {
      this.reset();
      this.cooldown=2;
      return Math.max(floor,dpr*(severe ? .82 : .90));
    }
    if(this.clean>=6 && dpr<limit) {
      this.reset();
      this.cooldown=3;
      return Math.min(limit,dpr+limit*.08);
    }
    return dpr;
  }
}
