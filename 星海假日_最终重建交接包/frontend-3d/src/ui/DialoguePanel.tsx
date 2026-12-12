import { useEffect, useRef, useState } from "react";

import type { AgentFrame, ChatReply, PlayerFrame } from "../types";

const EMOTION_LABEL: Record<string, string> = {
  neutral: "平静",
  happy: "愉快",
  disdain: "不屑",
  thinking: "思索",
};

const QUICK_LINES = [
  "刚刚带东西离开的人去了哪里？",
  "下午那场奇物公开演示还在工坊办吗？",
  "想买点配茶的小点心，该往哪走？",
  "你平日对什么有兴趣？",
  "这事该找谁打听？",
];

export function DialoguePanel({ agent, player, reply, pending, error, provider, pointedPlace, defaultPlace, onSend, onClose }: {
  pointedPlace?: string;
  defaultPlace?: string;
  agent: AgentFrame;
  player: PlayerFrame;
  reply: ChatReply | null;
  pending: boolean;
  error: string;
  provider?: string;
  onSend: (message: string, offeredItemId: string | null, offerMode: "show" | "gift") => Promise<boolean>;
  onClose: () => void;
}) {
  const [text, setText] = useState("");
  const [offered, setOffered] = useState<string | null>(null);
  const [mode, setMode] = useState<"show" | "gift">("show");
  const input = useRef<HTMLInputElement>(null);
  const destination = pointedPlace ?? defaultPlace;
  const invite = !offered && agent.id !== "bangboo" && reply?.action !== "follow_player";

  useEffect(() => {
    input.current?.focus();
  }, [agent.id]);

  const send = async () => {
    const message = text.trim();
    if (!message || pending) return;
    if (await onSend(message, offered, mode)) {
      setText((draft) => draft.trim() === message ? "" : draft);
    }
  };

  const source = reply?.inspector_debug.provider ?? provider;
  const sourceLabel = agent.id === "bangboo" || source === "scripted" ? "角色脚本" :
    source === "mock" ? "离线模拟" : source === "deepseek" ? "在线 · DeepSeek" : source;

  return (
    <div className="panel dialogue">
      <header>
        <img src={`/3d/ui/avatars/${agent.id}.svg`} alt={agent.name} />
        <div className="who">
          {agent.name}
          <em>{agent.status_badge}{sourceLabel && ` · ${sourceLabel}`}</em>
        </div>
        <div className="affinity">
          <span style={{ fontSize: 11, color: "var(--muted)" }}>好感 {Math.round(agent.affinity)}</span>
          <div className="score-bar">
            <i style={{ width: `${Math.max(0, Math.min(100, agent.affinity))}%` }} />
          </div>
        </div>
        <div className="emotion-badge">{EMOTION_LABEL[reply?.emotion ?? "neutral"] ?? "平静"}</div>
        <button className="action ghost" onClick={onClose}>
          结束 (Esc)
        </button>
      </header>

      <div className="speech">
        {error ? <span role="alert">这条消息没有收到回复。{error}</span> :
          pending ? "……" : reply?.speech || `${agent.name}看了你一眼，等着你开口。`}
        {!pending && reply?.inspector_debug.status === "degraded" && (
          <small className="reply-status" role="status">这是连接中断时的备用台词，可以重新发送。</small>
        )}
        {!pending && reply?.action && reply.action !== "none" && (
          <div style={{ marginTop: 6, fontSize: 11.5, color: "var(--gold)" }}>
            {reply.action === "follow_player" ? "已约好同行 · 按 Esc 结束对话后出发" :
              reply.action === "point_at" && pointedPlace ? `指向 · ${pointedPlace}` :
              `动作：${reply.action} → ${reply.target || "（无目标）"}`}
          </div>
        )}
      </div>

      {player.inventory.length > 0 && (
        <div className="offer-row">
          <span style={{ fontSize: 11.5, color: "var(--muted)" }}>出示/赠送背包物品：</span>
          {player.inventory.map((item, index) => (
            <span
              key={item}
              className={`offer-chip ${offered === item ? "selected" : ""}`}
              onClick={() => setOffered(offered === item ? null : item)}
            >
              {player.inventory_labels[index] ?? item}
            </span>
          ))}
          {offered && (
            <span className="offer-chip selected" onClick={() => setMode(mode === "show" ? "gift" : "show")}>
              {mode === "show" ? "仅出示（点此改为赠送）" : "赠送（点此改为仅出示）"}
            </span>
          )}
        </div>
      )}

      <div className="quick-row">
        {[...(invite && destination ? [`带我去${destination}吧`] : []),
          ...(invite ? ["陪我走走吧"] : []), ...QUICK_LINES].map((line) => (
          <span key={line} onClick={() => { setText(line); input.current?.focus(); }}>
            {line}
          </span>
        ))}
      </div>

      <div className="input-row">
        <input
          ref={input}
          value={text}
          placeholder="说点什么……（回车发送）"
          onChange={(event) => setText(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Escape") return;
            event.stopPropagation();
            if (event.key === "Enter" && !event.nativeEvent.isComposing) send();
          }}
          onKeyUp={(event) => event.stopPropagation()}
        />
        <button className="action" onClick={send} disabled={pending}>
          发送
        </button>
      </div>
    </div>
  );
}
