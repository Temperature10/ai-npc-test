import assert from "node:assert/strict";
import test from "node:test";
import { MotionTrack } from "../src/scene/motion.ts";

const pose = (x, z = 0, rot_y = 0) => ({ x, z, rot_y });
function at(track, now) {
  const out = pose(0);
  track.sample(now, out);
  return out;
}

test("spawn in place and walk at a constant speed between 5 Hz snapshots", () => {
  const track = new MotionTrack(pose(-8, 3), 42, 0);
  assert.deepEqual(at(track, 20), pose(-8, 3));
  track.update(pose(-7, 3), 43, 200);
  // Four separate render frames inside one packet interval.
  for (const [time, x] of [[200, -8], [250, -7.75], [300, -7.5], [350, -7.25]]) {
    assert.equal(at(track, time).x, x);
  }
  track.update(pose(-6, 3), 44, 400);
  assert.equal(at(track, 450).x, -6.75);
  assert.equal(at(track, 900).x, -6);
});

test("same-tick packets preserve progress and early packets start at the visible pose", () => {
  const track = new MotionTrack(pose(0), 0, 0);
  track.update(pose(1), 1, 200);
  track.update(pose(1), 1, 250);
  assert.equal(at(track, 300).x, 0.5);
  track.update(pose(2), 2, 300);
  assert.equal(at(track, 300).x, 0.5);
  assert.equal(at(track, 400).x, 1.25);
});

test("cross the yaw boundary by the short arc; snap on teleport, reconnect and reset", () => {
  const track = new MotionTrack(pose(0, 0, Math.PI - 0.1), 1, 0);
  track.update(pose(0, 0, -Math.PI + 0.1), 2, 200);
  assert.ok(Math.abs(at(track, 300).rot_y - Math.PI) < 1e-6);
  track.update(pose(25), 3, 400);
  assert.equal(at(track, 400).x, 25);
  track.update(pose(24), 4, 1500);
  assert.equal(at(track, 1500).x, 24);
  track.update(pose(23), 0, 1600);
  assert.equal(at(track, 1600).x, 23);
});
