import { useState } from "react";

import type { QuestFrame } from "../types";
import "./quest.css";

const routes = { office: "万事屋", visit: "假日寻访", table: "海风圆桌" } as const;
type Route = keyof typeof routes;

function routeOf(quest: QuestFrame): Route {
  if (quest.track === "side") return "visit";
  return quest.quest_id === "Q4_weekend_trip" ? "table" : "office";
}

function nextStep(quest: QuestFrame) {
  return quest.steps?.[quest.stage] ?? quest.description;
}

export function QuestBoard({ mainline, side, activeQuest, onAccept, sideCoins }: {
  mainline: QuestFrame[];
  side: QuestFrame[];
  activeQuest: string | null;
  onAccept: (questId: string) => void;
  sideCoins: number;
}) {
  const all = [...mainline, ...side];
  const tracked = all.find((q) => q.quest_id === activeQuest && q.accepted && !q.completed);
  const [tab, setTab] = useState<Route>(tracked ? routeOf(tracked) : "office");
  const [folded, setFolded] = useState(false);
  const quests = all.filter((q) => routeOf(q) === tab);
  const canPractice = !mainline.find((q) => routeOf(q) === "table")?.accepted;
  const guide = {
    office: "按顺序完成三份委托，解锁海风圆桌。靠近居民按 E 对话。",
    visit: `任选一项，问路后到场签到。寻访独立结算，已获得 ${sideCoins} 币。`,
    table: canPractice
      ? "完成万事屋三份委托后可接取。现在按 G 也能练习，练习不结算奖励。"
      : "按 G 打开圆桌。选出符合限制的方案，争取四人一致赞成。",
  };

  return (
    <aside className="panel quest-board" aria-label="委托手帐">
      <button className="quest-toggle" aria-expanded={!folded} onClick={() => setFolded(!folded)}>
        <strong>委托手帐</strong>
        <span>已完成 {all.filter((q) => q.completed).length}/{all.length}</span>
        {folded ? "展开" : "收起"}
      </button>
      {tracked && (folded || routeOf(tracked) !== tab) && (
        <button className="quest-current" onClick={() => { setTab(routeOf(tracked)); setFolded(false); }}>
          <strong>追踪 · {tracked.title}</strong>
          {nextStep(tracked)}
        </button>
      )}
      {!folded && <>
        <div className="tabs" role="group" aria-label="玩法路线">
          {(Object.keys(routes) as Route[]).map((id) => (
            <button key={id} className={`tab ${tab === id ? "active" : ""}`}
              aria-pressed={tab === id} onClick={() => setTab(id)}>
              {routes[id]}
            </button>
          ))}
        </div>
        <div className="quest-list" key={tab}>
          <p className="quest-guide">{guide[tab]}</p>
          {quests.map((quest) => {
            const current = quest === tracked;
            const lockedBy = quest.track === "mainline" && !quest.accepted
              ? mainline.slice(0, mainline.indexOf(quest)).find((q) => !q.completed)
              : undefined;
            const status = quest.completed ? "done" : current ? "tracking" : lockedBy ? "locked" : "";
            return (
              <article key={quest.quest_id} data-quest-id={quest.quest_id} className={`quest-card ${status}`}>
                <header>
                  <h4><span>{quest.quest_id.split("_")[0]}</span> {quest.title.replace(/^【.+?】/, "")}</h4>
                  <span>+{quest.reward_coins} 币</span>
                </header>
                {quest.completed ? <p className="quest-paid">✓ 已完成</p> :
                  lockedBy ? <p>未解锁 · 先完成「{lockedBy.title}」</p> :
                    <p className="quest-step">
                      {quest.accepted && <b>
                        {current ? "追踪中" : "已接取"}
                        {quest.steps?.length ? ` ${quest.stage + 1}/${quest.steps.length}` : ""}
                      </b>}
                      {nextStep(quest)}
                    </p>
                }
                {!quest.completed && !lockedBy && (
                  <div className="quest-actions">
                    {!current && (
                      <button className={`action${quest.accepted ? " ghost" : ""}`}
                        onClick={() => onAccept(quest.quest_id)}>
                        {quest.accepted ? "继续追踪" : "接取"}
                      </button>
                    )}
                    <details>
                      <summary>查看委托</summary>
                      <p>{quest.description}</p>
                      <ol className="steps">
                        {quest.steps?.map((step, index) => (
                          <li key={index} aria-current={index === quest.stage ? "step" : undefined}>
                            {index < quest.stage ? "✓ " : ""}{step}
                          </li>
                        ))}
                      </ol>
                    </details>
                  </div>
                )}
              </article>
            );
          })}
          {tab === "office" && quests.every((q) => q.completed) && (
            <button className="action" onClick={() => setTab("table")}>
              前往海风圆桌 →
            </button>
          )}
        </div>
      </>}
    </aside>
  );
}
