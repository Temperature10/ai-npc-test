import type { Person } from "./types";
import { pathPosition, type Path } from "./vendor/aiTownPath";

export type Motion = {kind:"motion"; sequence:number; motion_tick:number; tick:number; player:Person};

const clamp=(value:number,min:number,max:number)=>Math.max(min,Math.min(max,value));

// A world snapshot is not a render frame. Keep a short time-ordered buffer so the
// player's camera and mesh share the exact same sub-frame pose even between packets.
// Only the server controls collision, travel, animation state and actual coordinates.
export class ActorTrack {
  private path:Path=[];
  private stamp:number;
  private sequence=0;
  private period:number;
  private lastTime:number;
  private rendered:number;
  private facing:number;
  readonly pose:Person;

  constructor(person:Person,stamp:number,now:number,period=200) {
    this.pose={...person};
    this.facing=person.yaw;
    this.stamp=stamp;
    this.period=period;
    this.lastTime=this.rendered=now;
    this.path=[[person.x,person.z,0,0,now-period],[person.x,person.z,0,0,now]];
  }

  push(p:Person,stamp:number,now:number,sequence=0) {
    if (stamp<this.stamp || sequence<this.sequence) return;
    const steps=stamp-this.stamp;
    const dt=now-this.lastTime;
    const last=this.path[this.path.length-1];
    const wasMoving=this.pose.moving;
    this.stamp=stamp;
    this.sequence=sequence;
    this.facing=p.yaw;
    if(p.vehicle!==this.pose.vehicle) {
      // Boarding, docking or recovery is a cut between two different rigs.
      this.pose.vehicle=p.vehicle;
      this.pose.x=p.x;this.pose.z=p.z;this.pose.yaw=p.yaw;
      this.lastTime=this.rendered=now;
      this.path=[[p.x,p.z,0,0,now-this.period],[p.x,p.z,0,0,now]];
    }
    if(p.vehicle) {
      this.pose.speed=p.speed;this.pose.stroke=p.stroke;this.pose.steer=p.steer;
      this.pose.rowing=p.rowing;this.pose.brake=p.brake;this.pose.slip=p.slip;
    }
    this.pose.moving=p.moving;
    this.pose.running=p.running;
    this.pose.seat_height=p.seat_height;
    this.pose.seat_id=p.seat_id;
    this.pose.seat_pose=p.seat_pose;
    // An input acknowledgement, stop, focus or a second copy via HTTP cannot
    // restart the interpolation segment for a pose already in the queue.
    if (last!==this.path[this.path.length-1] || (p.x===last[0] && p.z===last[1])) return;
    const frameTime=this.period;
    const expected=last[4]+Math.max(1,steps)*frameTime;
    let at=expected+clamp((now-expected)*.13,-frameTime*.08,frameTime*.08);
    if (dt>frameTime*4 || steps>4 || !wasMoving || Math.abs(at-now)>frameTime*2) {
      // First step or reconnection. Never interpolate through seconds of hidden-tab backlog.
      at=now;
      this.path=[[last[0],last[1],0,0,now-frameTime]];
    }
    this.lastTime=now;
    this.path.push([p.x,p.z,0,0,at]);
    if(this.path.length>7)this.path.shift();
  }

  sample(now:number) {
    const dt=clamp((now-this.rendered)/1000,0,.08);
    this.rendered=now;
    const time=now-this.period*1.12;
    const last=this.path[this.path.length-1], prior=this.path[this.path.length-2];
    const target=pathPosition(this.path,time).position;
    // Cover rare late packets with <=25 ms of visual velocity. Never speculate
    // around an entire corner, or after the server has acknowledged a stop.
    if (this.pose.moving && time>last[4]) {
      const ahead=Math.min(time-last[4],25)/(last[4]-prior[4]);
      target.x+=(last[0]-prior[0])*ahead;
      target.y+=(last[1]-prior[1])*ahead;
    }
    const p=this.pose;
    const ease=Math.hypot(p.x-target.x,p.z-target.y)>5 ? 1 : 1-Math.exp(-65*dt);
    p.x+=(target.x-p.x)*ease;
    p.z+=(target.y-p.z)*ease;
    const delta=this.facing-p.yaw;
    p.yaw+=Math.atan2(Math.sin(delta),Math.cos(delta))*(1-Math.exp(-19*dt));
    return p;
  }
}
