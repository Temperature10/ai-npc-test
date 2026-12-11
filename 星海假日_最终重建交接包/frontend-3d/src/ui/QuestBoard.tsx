import { useState } from "react";

import type { QuestFrame } from "../types";

export function QuestBoard({ mainline, side, activeQuest, onAccept, sideCoins }: {
  mainline: QuestFrame[];
  side: QuestFrame[];
  activeQuest: string | null;
  onAccept: (questId: string) => void;
  sideCoins: number;
}) {
  const [tab, setTab] = useState<"mainline" | "side">("mainline");
  const quests = tab === "mainline" ? mainline : side;

  return (
    <div className="panel quest-board">
      <div className="tabs">
        <div className={`tab ${tab === "mainline" ? "active" : ""}`} onClick={() => setTab("mainline")}>
          主线委托 Q1–Q4
        </div>
        <div className={`tab ${tab === "side" ? "active" : ""}`} onClick={() => setTab("side")}>
          假日寻访 S1–S3
        </div>
      </div>
      {tab === "side" && (
        <p style={{ fontSize: 11.5, color: "var(--muted)", margin: "0 0 8px" }}>
          支线账目独立结算，已得 {sideCoins} 币。寻访期间不高亮终点，靠问路与 3D 指向标抵达后按 F 签到。
        </p>
      )}
      {quests.map((quest) => (
        <div key={quest.quest_id} data-quest-id={quest.quest_id} className={`quest-card ${quest.completed ? "done" : ""}`}>
          <h4>
            {quest.title}
            {quest.quest_id === activeQuest && <span className="chip" style={{ marginLeft: 6 }}>进行中</span>}
          </h4>
          <p>{quest.description}</p>
          {quest.steps && (
            <ol className="steps">
              {quest.steps.map((step, index) => (
                <li key={step} style={{ color: index < quest.stage ? "var(--ok)" : undefined }}>
                  {index < quest.stage ? "✓ " : ""}
                  {step}
                </li>
              ))}
            </ol>
          )}
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <span style={{ fontSize: 11.5, color: "var(--gold)" }}>+{quest.reward_coins} 币</span>
            {quest.completed ? (
              <span style={{ fontSize: 11.5, color: "var(--ok)" }}>已完成</span>
            ) : quest.accepted ? (
              <span style={{ fontSize: 11.5, color: "var(--muted)" }}>已接取</span>
            ) : (
              <button className="action" onClick={() => onAccept(quest.quest_id)}>
                接取
              </button>
            )}
          </div>
        </div>
      ))}
    </div>
  );
}
