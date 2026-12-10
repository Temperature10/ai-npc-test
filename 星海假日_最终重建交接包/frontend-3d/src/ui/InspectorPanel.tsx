import { useState } from "react";

import type { InspectorDebug, StarbookPost } from "../types";

const SLOT_LABELS: Record<string, string> = {
  address_term: "称呼",
  preferences: "最新偏好",
  recent_status: "近况",
  open_loop: "未完话题",
};

function Scratchpad({ scratchpad, applied }: { scratchpad: Record<string, unknown>; applied?: Record<string, string> }) {
  return (
    <div>
      {Object.keys(SLOT_LABELS).map((slot) => {
        const value = (scratchpad?.[slot] as string) || "";
        const justChanged = Boolean(applied && applied[slot]);
        return (
          <div
            key={slot}
            className="mem-row"
            style={{
              background: justChanged ? "rgba(230,195,92,0.18)" : "rgba(255,255,255,0.06)",
              borderLeftColor: justChanged ? "var(--gold)" : "rgba(255,255,255,0.2)",
            }}
          >
            <b>{SLOT_LABELS[slot]}</b>
            {justChanged && <span className="score"> · 本轮刚更新</span>}
            <div>{value || <span className="score">（空）</span>}</div>
          </div>
        );
      })}
    </div>
  );
}

export function InspectorPanel({ inspector, starbook }: {
  inspector: InspectorDebug | null;
  starbook: StarbookPost[];
}) {
  const [tab, setTab] = useState<"starbook" | "inspector">("starbook");
  const gate = inspector?.decision_gate;
  const score = gate?.net_score ?? 0;
  const width = Math.max(0, Math.min(100, (score + 100) / 2));

  return (
    <div className="panel side-panel">
      <div className="tabs">
        <div className={`tab ${tab === "starbook" ? "active" : ""}`} onClick={() => setTab("starbook")}>
          小星书
        </div>
        <div className={`tab ${tab === "inspector" ? "active" : ""}`} onClick={() => setTab("inspector")}>
          脑内透视台
        </div>
      </div>
      <div className="body">
        {tab === "starbook" ? (
          starbook.length ? (
            starbook.map((post) => (
              <div key={post.id} className="starbook-card">
                <div className="meta">
                  <b>{post.author_name}</b>
                  <span>{post.time}</span>
                  <span className="tag">{post.location_label}</span>
                </div>
                <p>{post.text}</p>
              </div>
            ))
          ) : (
            <p style={{ fontSize: 12, color: "var(--muted)" }}>还没有动态。路上的居民聊到新鲜事时会发到这里。</p>
          )
        ) : !inspector ? (
          <p style={{ fontSize: 12, color: "var(--muted)" }}>
            和任意居民说一句话，这里会实时显示本轮召回了哪些记忆、哪些被认知沙箱拦下、便签改了什么、
            以及意愿门控是怎么算出来的。
          </p>
        ) : (
          <>
            <div className="inspect-block">
              <h5>✅ 本轮召回记忆（混合得分）</h5>
              {inspector.retrieved_memories.length ? (
                inspector.retrieved_memories.map((memory) => (
                  <div key={memory.id} className="mem-row">
                    <div>{memory.text}</div>
                    <div className="score">
                      #{memory.rank} {memory.source} · 总分 {memory.score.toFixed(3)} · BM25 {memory.bm25.toFixed(2)} ·
                      余弦 {memory.cosine.toFixed(2)} · 保留率 {memory.retention.toFixed(2)}
                      {memory.cooldown < 1 ? ` · 冷却×${memory.cooldown}` : ""}
                    </div>
                  </div>
                ))
              ) : (
                <p className="score">本轮没有召回任何动态记忆。</p>
              )}
            </div>
            <div className="inspect-block">
              <h5>🚫 认知沙箱拦截（{inspector.blocked_memories.length}）</h5>
              {inspector.blocked_memories.length ? (
                inspector.blocked_memories.slice(0, 6).map((memory) => (
                  <div key={memory.id} className="mem-row blocked">
                    <div>{memory.text}</div>
                    <div className="score">拦截原因：{memory.reason}</div>
                  </div>
                ))
              ) : (
                <p className="score">没有越权记忆被拦截。</p>
              )}
            </div>
            <div className="inspect-block">
              <h5>📝 常驻便签四槽位</h5>
              <Scratchpad scratchpad={inspector.scratchpad} applied={inspector.scratchpad_applied} />
              {inspector.followup_prompted && (
                <p className="score">跨日重逢追问指令已注入{inspector.followup_delivered ? "，且本轮已交付" : ""}。</p>
              )}
            </div>
            <div className="inspect-block">
              <h5>⚖️ 意愿门控（{gate?.version}）</h5>
              <div className="score">{gate?.formula}</div>
              <div className="score-bar">
                <i style={{ width: `${width}%` }} />
              </div>
              <div style={{ fontSize: 12 }}>
                净得分 <b>{score}</b> ·{" "}
                <span className={`verdict ${gate?.decision}`}>{gate?.decision}</span> · 特权动作
                {gate?.allow_privileged_actions ? "已放行" : "锁死"}
                {gate?.verified_item ? ` · 已核验实物 ${gate.verified_item}` : " · 未核验到实物"}
              </div>
              {inspector.blocked_action && (
                <div className="mem-row blocked" style={{ marginTop: 6 }}>
                  动作被沙箱拦截：{inspector.blocked_action.action} → {inspector.blocked_action.target || "（空）"}
                  <div className="score">原因：{inspector.blocked_action.reason}</div>
                </div>
              )}
            </div>
            <div className="score">
              模式 {inspector.mode} · {inspector.provider} · 延迟 {inspector.latency_ms} ms · tokens{" "}
              {inspector.tokens_used} · 状态 {inspector.status}
            </div>
          </>
        )}
      </div>
    </div>
  );
}
