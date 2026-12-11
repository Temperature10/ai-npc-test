import { useEffect, useRef, useState } from "react";
import { api } from "./api";

export type CameraMode = "follow" | "sandbox" | "theatre";
export interface ViewAngles { yaw: number; pitch: number }

function isTextField(target: EventTarget | null) {
  return target instanceof HTMLElement && Boolean(target.closest("input, textarea, select, [contenteditable=true]"));
}

export function useGameControls(mode: CameraMode, paused: boolean) {
  const surface = useRef<HTMLDivElement>(null);
  const view = useRef<ViewAngles>({ yaw: 0, pitch: 0.47 });
  const [capture, setCapture] = useState<"free" | "locked" | "local">("free");

  // Coalesce mouse turns and keep requests in order: a delayed walk must never overtake a stop.
  const desired = useRef({ dx: 0, dz: 0, sprint: false });
  const delivered = useRef(desired.current);
  const pending = useRef(false);

  useEffect(() => {
    const area = surface.current;
    if (!area) return;
    const keys = new Set<string>();
    let sprint = false;
    let localLook = false;
    let active = true;
    let locked = false;
    const flush = async () => {
      if (pending.current || delivered.current === desired.current) return;
      const command = desired.current;
      pending.current = true;
      try {
        await api.moveHold(command.dx, command.dz, command.sprint);
        delivered.current = command;
      } catch {
        // A later input sample will retry the latest command.
      } finally {
        pending.current = false;
        if (command !== desired.current) void flush();
      }
    };
    const sample = () => {
      const side = Number(keys.has("KeyD")) - Number(keys.has("KeyA"));
      const forward = Number(keys.has("KeyW")) - Number(keys.has("KeyS"));
      const yaw = mode === "follow" ? view.current.yaw : 0;
      const dx = Number((side * Math.cos(yaw) + forward * Math.sin(yaw)).toFixed(3));
      const dz = Number((side * Math.sin(yaw) - forward * Math.cos(yaw)).toFixed(3));
      const running = sprint && Boolean(dx || dz);
      const last = desired.current;
      if (dx !== last.dx || dz !== last.dz || running !== last.sprint) {
        desired.current = { dx, dz, sprint: running };
      }
      void flush();
    };
    const clear = () => {
      keys.clear();
      sprint = false;
      sample();
    };
    const release = () => {
      localLook = false;
      if (document.pointerLockElement === area) document.exitPointerLock();
      setCapture("free");
      clear();
    };
    const onLockChange = () => {
      const nowLocked = document.pointerLockElement === area;
      if (nowLocked && (paused || mode !== "follow")) { release(); return; }
      if (locked && !nowLocked) clear();
      locked = nowLocked;
      localLook = false;
      setCapture(locked ? "locked" : "free");
    };
    const fallback = () => {
      if (active && !paused && mode === "follow") {
        localLook = true;
        setCapture("local");
      }
    };
    const down = (event: MouseEvent) => {
      if (paused || event.button > 2 || event.button === 1) return;
      if (event.button === 2) { sprint = true; sample(); }
      if (mode !== "follow" || document.pointerLockElement === area || localLook) return;
      if (!area.requestPointerLock) { fallback(); return; }
      try { area.requestPointerLock()?.catch(fallback); } catch { fallback(); }
    };
    const move = (event: MouseEvent) => {
      if (paused || mode !== "follow") return;
      if (document.pointerLockElement !== area &&
          !(localLook && event.target instanceof Node && area.contains(event.target))) return;
      view.current.yaw += event.movementX * 0.0025;
      view.current.pitch = Math.max(0.12, Math.min(1.25, view.current.pitch + event.movementY * 0.0025));
    };
    const up = (event: MouseEvent) => {
      if (event.button === 2) { sprint = false; sample(); }
    };
    const menu = (event: MouseEvent) => { if (!paused) event.preventDefault(); };
    const keydown = (event: KeyboardEvent) => {
      if (event.code === "Escape") { release(); return; }
      if (paused || isTextField(event.target) || event.ctrlKey || event.metaKey || event.altKey) return;
      if (["KeyW", "KeyA", "KeyS", "KeyD"].includes(event.code)) {
        event.preventDefault();
        keys.add(event.code);
        sample();
      }
    };
    const keyup = (event: KeyboardEvent) => { if (keys.delete(event.code)) sample(); };
    const hidden = () => { if (document.hidden) release(); };
    if (paused) release();
    area.addEventListener("mousedown", down);
    area.addEventListener("contextmenu", menu);
    document.addEventListener("pointerlockchange", onLockChange);
    document.addEventListener("mousemove", move);
    document.addEventListener("visibilitychange", hidden);
    window.addEventListener("mouseup", up);
    window.addEventListener("keydown", keydown);
    window.addEventListener("keyup", keyup);
    window.addEventListener("blur", release);
    window.addEventListener("pagehide", release);
    const timer = window.setInterval(sample, 60);
    return () => {
      active = false;
      window.clearInterval(timer);
      area.removeEventListener("mousedown", down);
      area.removeEventListener("contextmenu", menu);
      document.removeEventListener("pointerlockchange", onLockChange);
      document.removeEventListener("mousemove", move);
      document.removeEventListener("visibilitychange", hidden);
      window.removeEventListener("mouseup", up);
      window.removeEventListener("keydown", keydown);
      window.removeEventListener("keyup", keyup);
      window.removeEventListener("blur", release);
      window.removeEventListener("pagehide", release);
      release();
    };
  }, [mode, paused]);
  return { surface, view, capture };
}
