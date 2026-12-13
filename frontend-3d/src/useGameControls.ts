import { useEffect, useRef, useState } from "react";
import { api } from "./api";

export type CameraMode = "follow" | "sandbox" | "theatre";
export interface ViewAngles { yaw: number; pitch: number }

function isTextField(target: EventTarget | null) {
  return target instanceof HTMLElement && Boolean(target.closest("input, textarea, select, [contenteditable=true]"));
}

export function useGameControls(mode: CameraMode, paused: boolean,
                                moveHold: (dx: number, dz: number, sprint: boolean) => Promise<unknown> = api.moveHold,
                                initial: ViewAngles = { yaw: 0, pitch: 0.47 },
                                profile: "island" | "harbor" = "island") {
  const surface = useRef<HTMLDivElement>(null);
  const view = useRef<ViewAngles>(initial);
  const [capture, setCapture] = useState<"free" | "locked" | "local" | "alt">("free");

  // Coalesce mouse turns and keep requests in order: a delayed walk must never overtake a stop.
  const desired = useRef({ dx: 0, dz: 0, sprint: false });
  const delivered = useRef(desired.current);
  const pending = useRef(false);

  useEffect(() => {
    const area = surface.current;
    if (!area) return;
    const harbor = profile === "harbor";
    const keys = new Set<string>();
    let sprint = false;
    let localLook = false;
    let active = true;
    let locked = false;
    let intent: "free" | "look" | "alt" = "free";
    let waitingForUnlock = false;
    let requestId = 0;
    let cursor: {x:number; y:number} | null = null;
    let firstMotion = true;
    const flush = async () => {
      if (pending.current || delivered.current === desired.current) return;
      const command = desired.current;
      pending.current = true;
      try {
        await moveHold(command.dx, command.dz, command.sprint);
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
      // A diagonal has length √2. Rotate the unit vector so each component stays in [-1,1].
      const norm = Math.hypot(side, forward) || 1;
      const dx = Number(((side * Math.cos(yaw) + forward * Math.sin(yaw)) / norm).toFixed(3));
      const dz = Number(((side * Math.sin(yaw) - forward * Math.cos(yaw)) / norm).toFixed(3));
      const running = (harbor ? keys.has("ShiftLeft") || keys.has("ShiftRight") : sprint) && Boolean(dx || dz);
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
      cursor = null;
      firstMotion = true;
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
        firstMotion = true;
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
      if (harbor && event.button!==0) return;
      if (event.button === 2) { sprint = true; sample(); }
      if (mode === "follow" && intent === "free") enterLook();
    };
    const move = (event: MouseEvent) => {
      if (intent !== "look" || paused || mode !== "follow") return;
      const captured = document.pointerLockElement === area;
      if (!captured && !(localLook && event.target instanceof Node && area.contains(event.target))) {
        cursor = null;
        return;
      }
      let dx=event.movementX,dy=event.movementY;
      if (harbor) {
        if (!canLook()) return;
        if (!captured) {
          // Embedded browsers may deny pointer lock. Never inherit the delta
          // from moving across a menu, another tab or a re-centred cursor.
          const before=cursor;
          cursor={x:event.clientX,y:event.clientY};
          if (!before) return;
          dx=cursor.x-before.x;dy=cursor.y-before.y;
        }
        const jump=Math.hypot(dx,dy);
        const limit=firstMotion?105:350;
        firstMotion=false;
        if (!Number.isFinite(jump) || jump>limit) return;
      }
      view.current.yaw += dx * 0.0025;
      view.current.pitch = Math.max(harbor ? -.83 : .12, Math.min(1.25, view.current.pitch + dy * 0.0025));
    };
    const up = (event: MouseEvent) => {
      if (!harbor && event.button === 2) { sprint = false; sample(); }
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
      if (harbor && (event.code==="ShiftLeft" || event.code==="ShiftRight")) {
        keys.add(event.code);
        sample();
        return;
      }
      if (["KeyW", "KeyA", "KeyS", "KeyD"].includes(event.code)) {
        event.preventDefault();
        // One keyboard gesture or a single primary click is sufficient. Mouse
        // motion steers without holding either button. Escape stays released.
        if(harbor && !event.repeat && intent==="free" && mode==="follow") enterLook();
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
    const timer = window.setInterval(sample, harbor ? 40 : 60);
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
  }, [mode, paused, moveHold, profile]);
  return { surface, view, capture };
}
