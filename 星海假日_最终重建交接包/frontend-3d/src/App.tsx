import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { api, connectWorld } from "./api";
import { Scene } from "./scene/Scene";
import { DialoguePanel } from "./ui/DialoguePanel";
import { InspectorPanel } from "./ui/InspectorPanel";
import { QuestBoard } from "./ui/QuestBoard";
import { RoundtablePanel } from "./ui/RoundtablePanel";
import type { ChatReply, InspectorDebug, MapPayload, RoundtableResult, RuntimeInfo, WorldTick } from "./types";

const INTERACT_RANGE = 2.6;
const LANDMARK_RANGE = 4.2;
type CameraMode = "follow" | "sandbox" | "theatre";

function distance(a: { x: number; z: number }, b: { x: number; z: number }) {
  return Math.hypot(a.x - b.x, a.z - b.z);
}

export default function App() {
  const [tick, setTick] = useState<WorldTick | null>(null);
  const [map, setMap] = useState<MapPayload | null>(null);
  const [runtime, setRuntime] = useState<RuntimeInfo | null>(null);
  const [talkingTo, setTalkingTo] = useState<string | null>(null);
  const [reply, setReply] = useState<ChatReply | null>(null);
  const [inspector, setInspector] = useState<InspectorDebug | null>(null);
  const [pending, setPending] = useState(false);
  const [toast, setToast] = useState("");
  const [cameraMode, setCameraMode] = useState<CameraMode>("follow");
  const [roundtableOpen, setRoundtableOpen] = useState(false);
  const [roundtable, setRoundtable] = useState<RoundtableResult | null>(null);
  const [roundtableRunning, setRoundtableRunning] = useState(false);
  const [moderatorMode, setModeratorMode] = useState("policy");
  const keys = useRef<Record<string, boolean>>({});
  const lastVector = useRef<string>("");
  const talkingRef = useRef<string | null>(null);

  talkingRef.current = talkingTo;

  const flash = useCallback((message: string) => {
    setToast(message);
    window.setTimeout(() => setToast((current) => (current === message ? "" : current)), 2600);
  }, []);

  useEffect(() => {
    api.map().then(setMap).catch(() => undefined);
    api.runtime().then(setRuntime).catch(() => undefined);
    api.state().then(setTick).catch(() => undefined);
    return connectWorld(setTick);
  }, []);

  // Latched movement: only post when the key combination actually changes.
  useEffect(() => {
    const interval = window.setInterval(() => {
      if (talkingRef.current || roundtableOpen) {
        if (lastVector.current !== "0,0") {
          lastVector.current = "0,0";
          void api.moveHold(0, 0, false);
        }
        return;
      }
      const dx = (keys.current.d ? 1 : 0) - (keys.current.a ? 1 : 0);
      const dz = (keys.current.s ? 1 : 0) - (keys.current.w ? 1 : 0);
      const sprint = Boolean(keys.current.shift);
      const signature = `${dx},${dz},${sprint}`;
      if (signature === lastVector.current) return;
      lastVector.current = signature;
      void api.moveHold(dx, dz, sprint).catch(() => undefined);
    }, 60);
    return () => window.clearInterval(interval);
  }, [roundtableOpen]);

  const nearestAgent = useMemo(() => {
    if (!tick) return null;
    const candidates = tick.agents
      .map((agent) => ({ agent, d: distance(agent, tick.player) }))
      .filter((entry) => entry.d <= INTERACT_RANGE + 1.2)
      .sort((a, b) => a.d - b.d);
    return candidates.length ? candidates[0].agent : null;
  }, [tick]);

  const nearestLandmark = useMemo(() => {
    if (!tick || !map) return null;
    const candidates = map.landmarks
      .map((landmark) => ({ landmark, d: distance(landmark, tick.player) }))
      .filter((entry) => entry.d <= LANDMARK_RANGE + 1.5)
      .sort((a, b) => a.d - b.d);
    return candidates.length ? candidates[0].landmark : null;
  }, [tick, map]);

  const openChat = useCallback(
    async (agentId: string) => {
      setTalkingTo(agentId);
      setReply(null);
      setInspector(null);
    },
    [],
  );

  const closeChat = useCallback(async () => {
    const target = talkingRef.current;
    setTalkingTo(null);
    setReply(null);
    if (target) await api.endChat(target).catch(() => undefined);
  }, []);

  const send = useCallback(
    async (message: string, offeredItemId: string | null, offerMode: "show" | "gift") => {
      if (!talkingRef.current) return;
      setPending(true);
      try {
        const result = await api.chat({
          target_agent_id: talkingRef.current,
          player_message: message,
          offered_item_id: offeredItemId,
          offer_mode: offerMode,
        });
        setReply(result);
        setInspector(result.inspector_debug);
      } catch (error) {
        flash(String(error).slice(0, 120));
      } finally {
        setPending(false);
      }
    },
    [flash],
  );

  const interactLandmark = useCallback(async () => {
    if (!nearestLandmark) return;
    if (nearestLandmark.id === "shop") {
      const result = (await api.buy("tea_snack")) as { ok?: boolean; error?: string };
      flash(result.ok ? "买到了清茶佐餐茶点（-50 币）" : `购买失败：${result.error}`);
      return;
    }
    const result = (await api.checkin(nearestLandmark.id)) as {
      ok?: boolean;
      error?: string;
      message?: string;
      reward_coins?: number;
    };
    flash(result.ok ? `寻访签到成功，+${result.reward_coins} 币` : result.message || `这里没有可签到的委托（${result.error}）`);
  }, [nearestLandmark, flash]);

  const runRoundtable = useCallback(
    async (topic: string) => {
      setRoundtableRunning(true);
      setCameraMode("theatre");
      try {
        setRoundtable(await api.roundtable(topic, moderatorMode));
      } catch (error) {
        flash(String(error).slice(0, 120));
      } finally {
        setRoundtableRunning(false);
      }
    },
    [moderatorMode, flash],
  );

  useEffect(() => {
    const down = (event: KeyboardEvent) => {
      const key = event.key.toLowerCase();
      if (["w", "a", "s", "d"].includes(key)) keys.current[key] = true;
      if (key === "shift") keys.current.shift = true;
      if (event.target instanceof HTMLInputElement) return;
      if (key === "e" && nearestAgent && !talkingRef.current) void openChat(nearestAgent.id);
      if (key === "f") void interactLandmark();
      if (key === "g") {
        setRoundtableOpen(true);
        setCameraMode("theatre");
      }
      if (key === "tab") {
        event.preventDefault();
        setCameraMode((mode) => (mode === "follow" ? "sandbox" : "follow"));
      }
      if (key === "escape") {
        if (talkingRef.current) void closeChat();
        setRoundtableOpen(false);
        setCameraMode("follow");
      }
    };
    const up = (event: KeyboardEvent) => {
      const key = event.key.toLowerCase();
      if (["w", "a", "s", "d"].includes(key)) keys.current[key] = false;
      if (key === "shift") keys.current.shift = false;
    };
    window.addEventListener("keydown", down);
    window.addEventListener("keyup", up);
    return () => {
      window.removeEventListener("keydown", down);
      window.removeEventListener("keyup", up);
    };
  }, [nearestAgent, openChat, closeChat, interactLandmark]);

  const agent = tick?.agents.find((entry) => entry.id === talkingTo) ?? null;
  const names = useMemo(() => {
    const out: Record<string, string> = { player: "联络官" };
    for (const [id, info] of Object.entries(runtime?.characters ?? {})) out[id] = info.name;
    return out;
  }, [runtime]);

  return (
    <div className="stage">
      <Scene tick={tick} map={map} cameraMode={cameraMode} />
      {!tick && <div className="loading">正在连接星海假日小镇……</div>}
      <div className="hud">
        <div className="panel topbar" data-testid="topbar">
          <b>星海假日 · 跨界万事屋</b>
          <span className="chip">{tick?.game_time.label ?? "Day 1"}</span>
          <span className="chip">金币 {tick?.player.coins ?? 0}</span>
          <span className="chip">支线 {tick?.player.side_quest_coins_earned ?? 0}</span>
          <span className="chip">
            背包 {tick?.player.inventory_labels.length ? tick.player.inventory_labels.join("、") : "空"}
          </span>
          <span className="chip">{runtime ? `${runtime.provider}${runtime.model ? ` · ${runtime.model}` : ""}` : "…"}</span>
          <span className="chip">视角 {cameraMode === "follow" ? "跟拍" : cameraMode === "sandbox" ? "沙盘" : "剧场"}</span>
        </div>

        {tick && (
          <QuestBoard
            mainline={tick.quests}
            side={tick.side_quests}
            activeQuest={tick.active_quest}
            sideCoins={tick.player.side_quest_coins_earned}
            onAccept={async (questId) => {
              const result = (await api.acceptQuest(questId)) as { ok?: boolean; error?: string };
              flash(result.ok ? "已接取委托" : `接取失败：${result.error}`);
            }}
          />
        )}

        <InspectorPanel inspector={inspector} starbook={tick?.starbook_feed ?? []} />

        {agent && tick && (
          <DialoguePanel
            agent={agent}
            player={tick.player}
            reply={reply}
            pending={pending}
            onSend={send}
            onClose={() => void closeChat()}
          />
        )}

        {!agent && (
          <div className="panel hint-bar">
            <span>
              <kbd>W A S D</kbd> 移动
            </span>
            <span>
              <kbd>Shift</kbd> 冲刺
            </span>
            <span>
              <kbd>E</kbd> {nearestAgent ? `与${nearestAgent.name}对话` : "对话"}
            </span>
            <span>
              <kbd>F</kbd> {nearestLandmark ? `${nearestLandmark.name}·签到/购买` : "地标交互"}
            </span>
            <span>
              <kbd>G</kbd> 茶座圆桌
            </span>
            <span>
              <kbd>Tab</kbd> 切换视角
            </span>
            <span>
              <a href="/replay/" style={{ color: "var(--gold)" }}>
                /replay/ 双屏回放
              </a>
            </span>
          </div>
        )}

        {toast && <div className="toast">{toast}</div>}
      </div>

      {roundtableOpen && (
        <RoundtablePanel
          result={roundtable}
          running={roundtableRunning}
          mode={moderatorMode}
          names={names}
          onRun={runRoundtable}
          onModeChange={setModeratorMode}
          onClose={() => {
            setRoundtableOpen(false);
            setCameraMode("follow");
          }}
        />
      )}
    </div>
  );
}
