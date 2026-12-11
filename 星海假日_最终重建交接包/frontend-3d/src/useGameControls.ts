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
  const [capture, setCapture] = useState<"free" | "locked" | "local" | "alt">("free");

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
    let intent: "free" | "look" | "alt" = "free";
    let waitingForUnlock = false;
    let requestId = 0;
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
      intent = "free";
      waitingForUnlock = false;
      requestId++;
      localLook = false;
      if (document.pointerLockElement === area) document.exitPointerLock();
      setCapture("free");
      clear();
    };
    const canLook = () => active && !paused && mode === "follow" && !document.hidden &&
      document.hasFocus() && !isTextField(document.activeElement);
    const enterLook = () => {
      if (!canLook()) { release(); return; }
      intent = "look";
      const id = ++requestId;
      const fallback = () => {
        if (id !== requestId || intent !== "look" || !canLook()) return;
        localLook = true;
        setCapture("local");
      };
      if (!area.requestPointerLock) { fallback(); return; }
      try { area.requestPointerLock()?.catch(fallback); } catch { fallback(); }
    };
    const onLockChange = () => {
      const nowLocked = document.pointerLockElement === area;
      const wasLocked = locked;
      locked = nowLocked;
      if (nowLocked) {
        localLook = false;
        if (intent !== "look" || !canLook()) { document.exitPointerLock(); return; }
        setCapture("locked");
      } else if (waitingForUnlock) {
        waitingForUnlock = false;
        if (intent === "look") enterLook();
      } else if (wasLocked && intent === "look") {
        release(); // browser Escape or an external unlock
      }
    };
    const down = (event: MouseEvent) => {
      if (paused || intent === "alt" || event.altKey || event.button > 2 || event.button === 1) return;
      if (event.button === 2) { sprint = true; sample(); }
      if (mode === "follow" && intent === "free") enterLook();
    };
    const move = (event: MouseEvent) => {
      if (intent !== "look" || paused || mode !== "follow") return;
      if (document.pointerLockElement !== area &&
          !(localLook && event.target instanceof Node && area.contains(event.target))) return;
      view.current.yaw += event.movementX * 0.0025;
      view.current.pitch = Math.max(0.12, Math.min(1.25, view.current.pitch + event.movementY * 0.0025));
    };
    const up = (event: MouseEvent) => {
      if (event.button === 2) { sprint = false; sample(); }
    };
    const menu = (event: MouseEvent) => { if (!paused && intent !== "alt") event.preventDefault(); };
    const keydown = (event: KeyboardEvent) => {
      if (event.code === "Escape") { release(); return; }
      if (event.key === "Alt" && intent !== "free" && canLook()) {
        event.preventDefault();
        if (intent === "alt") return;
        intent = "alt";
        requestId++;
        localLook = false;
        clear();
        setCapture("alt");
        if (document.pointerLockElement === area) {
          waitingForUnlock = true;
          document.exitPointerLock();
        }
        return;
      }
      if (paused || intent === "alt" || isTextField(event.target) || event.ctrlKey || event.metaKey || event.altKey) return;
      if (["KeyW", "KeyA", "KeyS", "KeyD"].includes(event.code)) {
        event.preventDefault();
        keys.add(event.code);
        sample();
      }
    };
    const keyup = (event: KeyboardEvent) => {
      if (event.key === "Alt" && intent === "alt" && !event.altKey) {
        event.preventDefault();
        if (!canLook()) { release(); return; }
        intent = "look";
        if (!waitingForUnlock) enterLook();
      }
      if (keys.delete(event.code)) sample();
    };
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
