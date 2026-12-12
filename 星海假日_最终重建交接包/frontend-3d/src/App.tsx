import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { api, connectWorld } from "./api";
import { useGameControls, type CameraMode } from "./useGameControls";
import { Scene } from "./scene/Scene";
import { DialoguePanel } from "./ui/DialoguePanel";
import { InspectorPanel } from "./ui/InspectorPanel";
import { QuestBoard } from "./ui/QuestBoard";
import { RoundtablePanel } from "./ui/RoundtablePanel";
import type { ChatReply, InspectorDebug, MapPayload, RoundtableResult, RuntimeInfo, WorldTick } from "./types";

const INTERACT_RANGE = 2.6;
const LANDMARK_RANGE = 4.0;

function distance(a: { x: number; z: number }, b: { x: number; z: number }) {
  return Math.hypot(a.x - b.x, a.z - b.z);
}

export default function App() {
  const [tick, setTick] = useState<WorldTick | null>(null);
  const [map, setMap] = useState<MapPayload | null>(null);
  const [runtime, setRuntime] = useState<RuntimeInfo | null>(null);
  const [talkingTo, setTalkingTo] = useState<string | null>(null);
  const [openingChat, setOpeningChat] = useState(false);
  const [reply, setReply] = useState<ChatReply | null>(null);
  const [chatError, setChatError] = useState("");
  const [inspector, setInspector] = useState<InspectorDebug | null>(null);
  const [pending, setPending] = useState(false);
  const [toast, setToast] = useState("");
  const [cameraMode, setCameraMode] = useState<CameraMode>("follow");
  const [shopOpen, setShopOpen] = useState(false);
  const [buying, setBuying] = useState(false);
  const [roundtableOpen, setRoundtableOpen] = useState(false);
  const [roundtable, setRoundtable] = useState<RoundtableResult | null>(null);
  const [roundtableRunning, setRoundtableRunning] = useState(false);
  const [moderatorMode, setModeratorMode] = useState("policy");
  const { surface, view, capture } = useGameControls(cameraMode, openingChat || Boolean(talkingTo) || roundtableOpen || shopOpen);
  const chat = useRef<{ id: string; started: boolean; cancelled: boolean } | null>(null);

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
      .filter((entry) => entry.d <= (entry.landmark.id === "shop" ? 6 : LANDMARK_RANGE))
      .sort((a, b) => a.d - b.d);
    return candidates.length ? candidates[0].landmark : null;
  }, [tick, map]);

  const openChat = useCallback(async (id: string) => {
    if (chat.current) return;
    const session = { id, started: false, cancelled: false };
    chat.current = session;
    setOpeningChat(true);
    setReply(null);
    setChatError("");
    setInspector(null);
    try {
      await api.beginChat(id);
      session.started = true;
      if (session.cancelled) await api.endChat(id);
      else setTalkingTo(id);
    } catch {
      if (!session.cancelled) flash("暂时无法开始对话，请靠近后再试。");
    } finally {
      if (!session.started || session.cancelled) chat.current = null;
      setOpeningChat(false);
    }
  }, [flash]);

  const closeChat = useCallback(async () => {
    const session = chat.current;
    if (!session || session.cancelled) return;
    session.cancelled = true;
    setTalkingTo(null);
    setReply(null);
    setPending(false);
    if (session.started) {
      try { await api.endChat(session.id); }
      finally { chat.current = null; }
    }
  }, []);

  useEffect(() => {
    const endOnExit = () => {
      const session = chat.current;
      if (session) {
        navigator.sendBeacon("/api/chat/end", new Blob(
          [JSON.stringify({ target_agent_id: session.id })], { type: "application/json" }));
      }
    };
    window.addEventListener("pagehide", endOnExit);
    return () => window.removeEventListener("pagehide", endOnExit);
  }, []);

  const send = useCallback(
    async (message: string, offeredItemId: string | null, offerMode: "show" | "gift") => {
      const session = chat.current;
      if (!session?.started || session.cancelled) return false;
      setPending(true);
      setReply(null);
      setInspector(null);
      setChatError("");
      try {
        const result = await api.chat({
          target_agent_id: session.id,
          player_message: message,
          offered_item_id: offeredItemId,
          offer_mode: offerMode,
        });
        if (session.cancelled) return false;
        setReply(result);
        setInspector(result.inspector_debug);
        return true;
      } catch (error) {
        if (!session.cancelled) {
          setChatError(error instanceof TypeError ? "未能连接游戏服务。" :
            error instanceof Error ? error.message : "本次请求失败。");
        }
        return false;
      } finally {
        if (!session.cancelled) setPending(false);
      }
    },
    [],
  );

  const buyItem = async (id: string) => {
    if (buying || !runtime) return;
    setBuying(true);
    try {
      const result = (await api.buy(id)) as { ok: boolean; error?: string };
      flash(result.ok ? `已购入${runtime.shop[id].label}（-${runtime.shop[id].price} 币）` : `购买失败：${result.error}`);
      if (result.ok) setShopOpen(false);
    } catch (error) {
      flash(String(error));
    } finally {
      setBuying(false);
    }
  };

  const checkin = useCallback(async () => {
    if (!nearestLandmark) return;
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
      setRoundtable(null);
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
      if (key === "escape") {
        if (chat.current) void closeChat().catch(error => flash(String(error)));
        setShopOpen(false);
        if (roundtableOpen) setRoundtableOpen(false);
        setCameraMode("follow");
        return;
      }
      if (chat.current || roundtableOpen || shopOpen || event.repeat || event.ctrlKey || event.altKey || event.metaKey) return;
      if (event.target instanceof HTMLElement && event.target.closest("input, textarea, select, [contenteditable=true]")) return;
      if (key === "e" && nearestAgent) void openChat(nearestAgent.id);
      if (key === "f" && nearestLandmark) {
        if (nearestLandmark.id === "shop") setShopOpen(true);
        else void checkin().catch(error => flash(String(error)));
      }
      if (key === "g") {
        setRoundtableOpen(true);
        setCameraMode("theatre");
      }
      if (key === "tab") {
        event.preventDefault();
        setCameraMode((mode) => (mode === "follow" ? "sandbox" : "follow"));
      }
    };
    window.addEventListener("keydown", down);
    return () => window.removeEventListener("keydown", down);
  }, [nearestAgent, openChat, closeChat, nearestLandmark, checkin, flash, roundtableOpen, shopOpen]);

  const agent = tick?.agents.find((entry) => entry.id === talkingTo) ?? null;
  const trip = tick?.companion;
  const companion = tick?.agents.find((entry) => entry.id === trip?.agent_id);
  const landmarkName = (id?: string) => map?.landmarks.find((place) => place.id === id)?.name;
  const names = useMemo(() => {
    const out: Record<string, string> = { player: "联络官" };
    for (const [id, info] of Object.entries(runtime?.characters ?? {})) out[id] = info.name;
    return out;
  }, [runtime]);

  return (
    <div className="stage">
      <div ref={surface} className="game-surface" data-capture={capture} aria-label="小镇游戏画面">
        <Scene tick={tick} map={map} cameraMode={cameraMode} view={view} />
      </div>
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
          <span className="chip">{runtime?.provider === "mock" ? "离线对话 · mock" :
            runtime ? [runtime.provider, runtime.model].filter(Boolean).join(" · ") : "…"}</span>
          <span className="chip">视角 {cameraMode === "follow" ? "跟拍" : cameraMode === "sandbox" ? "沙盘" : "剧场"}</span>
        </div>

        {tick && (
          <QuestBoard
            mainline={tick.quests}
            side={tick.side_quests}
            activeQuest={tick.active_quest}
            sideCoins={tick.player.side_quest_coins_earned}
            onAccept={async (questId) => {
              const result = await api.acceptQuest(questId);
              flash(result.ok ? (result.already ? "已切换追踪" : "已接取委托") : `接取失败：${result.error}`);
            }}
          />
        )}

        <InspectorPanel inspector={inspector} starbook={tick?.starbook_feed ?? []} />

        {agent && tick && (
          <DialoguePanel
            pointedPlace={reply?.action === "point_at" ? landmarkName(reply.target) : undefined}
            defaultPlace={landmarkName("bench")}
            agent={agent}
            player={tick.player}
            reply={reply}
            error={chatError}
            provider={runtime?.provider}
            pending={pending}
            onSend={send}
            onClose={() => void closeChat().catch(error => flash(String(error)))}
          />
        )}

        {!agent && !roundtableOpen && !shopOpen && (
          <div className="panel hint-bar">
            {trip && companion && <div className="walk-status">
              <img src={`/3d/ui/avatars/${companion.id}.svg`} alt="" />
              <strong>{companion.name}{trip.waiting ? "在等你跟上" :
                trip.destination ? `正带你去${landmarkName(trip.destination) ?? "目的地"}` : "正跟着你"}</strong>
              <button className="hint-action" onClick={async () => {
                try {
                  const result = await api.endCompanion(companion.id);
                  flash(result.ok ? "已结束同行" : result.error ?? "请重试");
                } catch (error) { flash(String(error)); }
              }}>结束同行</button>
            </div>}
            <span>
              <kbd>W A S D</kbd> 移动
            </span>
            {cameraMode === "follow" && <span>
              {capture === "free" ? <><kbd>点击画面</kbd> 启用转向</> : capture === "alt" ?
                <><kbd>松开 Alt</kbd> 返回转向</> : <><kbd>移动鼠标</kbd> 转向 · <kbd>按住 Alt</kbd> 使用光标</>}
            </span>}
            <span><kbd>按住右键</kbd> 快跑</span>
            {capture !== "free" && <span><kbd>Esc</kbd> 释放鼠标</span>}
            <span>
              <kbd>E</kbd> {nearestAgent ? `与${nearestAgent.name}对话` : "对话"}
            </span>
            {nearestLandmark ? <button className="hint-action" onClick={() => {
              if (nearestLandmark.id === "shop") setShopOpen(true);
              else void checkin().catch(error => flash(String(error)));
            }}>
              <kbd>F</kbd> {nearestLandmark.name} · {nearestLandmark.id === "shop" ? "打开摊位" : "签到"}
            </button> : <span><kbd>F</kbd> 地标交互</span>}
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

      {shopOpen && (
        <div className="modal-backdrop" onClick={() => setShopOpen(false)}>
          <section role="dialog" aria-label="狡兔奇物摊" className="panel modal shop-menu" onClick={e => e.stopPropagation()}>
            <h3>狡兔奇物摊</h3>
            {Object.entries(runtime?.shop ?? {}).map(([id, item]) =>
              <button className="action" key={id} disabled={buying} onClick={() => void buyItem(id)}>
                {item.label} · {item.price} 币
              </button>
            )}
            <button className="action ghost" onClick={() => {
              setShopOpen(false);
              void checkin().catch(error => flash(String(error)));
            }}>在摊位签到</button>
            <button className="action ghost" onClick={() => setShopOpen(false)}>关闭</button>
          </section>
        </div>
      )}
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
