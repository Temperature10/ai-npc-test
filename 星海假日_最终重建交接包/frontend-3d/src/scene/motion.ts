export interface Pose {
  x: number;
  z: number;
  rot_y: number;
}

// Town snapshots arrive every 200 ms. Render the last confirmed segment over one
// tick, without predicting through walls or changing any simulation coordinates.
const TICK_MS = 200;

export class MotionTrack {
  private from: Pose;
  private to: Pose;
  private tick: number;
  private start: number;

  constructor(pose: Pose, tick: number, now: number) {
    this.from = { ...pose };
    this.to = { ...pose };
    this.tick = tick;
    this.start = now;
  }

  sample(now: number, out: Pose) {
    const t = Math.max(0, Math.min(1, (now - this.start) / TICK_MS));
    const yaw = this.to.rot_y - this.from.rot_y;
    out.x = this.from.x + (this.to.x - this.from.x) * t;
    out.z = this.from.z + (this.to.z - this.from.z) * t;
    out.rot_y = this.from.rot_y + Math.atan2(Math.sin(yaw), Math.cos(yaw)) * t;
  }

  update(pose: Pose, tick: number, now: number) {
    if (tick === this.tick && pose.x === this.to.x && pose.z === this.to.z && pose.rot_y === this.to.rot_y) return;
    const steps = tick - this.tick;
    const jumped = Math.hypot(pose.x - this.to.x, pose.z - this.to.z) > 2 * Math.max(1, steps);
    if (steps < 0 || steps > 3 || now - this.start > 800 || jumped) {
      Object.assign(this.from, pose);
    } else {
      // A packet can arrive mid-frame. Start at the pose actually on screen.
      this.sample(now, this.from);
    }
    Object.assign(this.to, pose);
    this.tick = tick;
    this.start = now;
  }
}
