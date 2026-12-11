import { ConstraintBoard } from "./ConstraintBoard";
import type { RoundtableResult } from "../types";

export function RoundtablePanel({ result, running, mode, onRun, onModeChange, onClose, names }: {
  result: RoundtableResult | null;
  running: boolean;
  mode: string;
  onRun: (topic: string) => void;
  onModeChange: (mode: string) => void;
  onClose: () => void;
  names: Record<string, string>;
}) {
  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="panel modal" onClick={(event) => event.stopPropagation()}>
        <h3>海风露天茶座 · 圆桌共创</h3>
        <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap", marginBottom: 12 }}>
          <span style={{ fontSize: 12, color: "var(--muted)" }}>帕姆主持策略：</span>
          {["none", "rule", "policy"].map((option) => (
            <span
              key={option}
              className={`offer-chip ${mode === option ? "selected" : ""}`}
              onClick={() => onModeChange(option)}
            >
              {option === "none" ? "不插话" : option === "rule" ? "固定轮次" : "黑板协商"}
            </span>
          ))}
          <button className="action" disabled={running} onClick={() => onRun("weekend_trip_01")}>
            标准议题
          </button>
          <button className="action ghost" disabled={running} onClick={() => onRun("weekend_trip_dynamic")}>
            带今日突发状况
          </button>
          <button className="action ghost" onClick={onClose}>
            关闭
          </button>
        </div>

        {running && <p style={{ fontSize: 13 }}>四人正在商议……</p>}

        {result && (
          <>
            <div className={result.blackboard_history ? "roundtable-with-board" : ""}>
              {result.blackboard_history && <ConstraintBoard board={result.blackboard_history} finalPlan={result.final_plan} />}
              <div style={{ marginBottom: 12 }}>
                {result.turns.map((turn, index) => (
                  <div key={index} className={`turn-row ${turn.role_type === "moderator" ? "moderator" : ""}`}>
                    <b>[{turn.turn}] {names[turn.speaker] ?? turn.speaker}</b>：{turn.speech}
                  </div>
                ))}
              </div>
            </div>
            <div className="panel" style={{ padding: 12 }}>
              <div style={{ fontSize: 13, marginBottom: 8 }}>
                最终方案：<b style={{ color: "var(--gold)" }}>
                  {result.final_plan.spot_label} + {result.final_plan.budget_label} + {result.final_plan.activity_label}
                </b>
                （人均 {result.final_plan.per_person_cost} 币 · 标签 {result.final_plan.tags.join("/")}）
              </div>
              {result.votes.map((vote) => (
                <div key={vote.agent_id} className="vote-row">
                  <b>{vote.name}</b>
                  <span className={`vote-pill ${vote.approve ? "yes" : "no"}`}>
                    {vote.approve ? "赞成（经硬约束复核）" : "反对"}
                  </span>
                  <span style={{ color: "var(--muted)" }}>
                    模型主观票：{vote.model_approve ? "赞成" : "反对"}
                    {vote.violated_constraint ? ` · 引擎判违规：${vote.violated_constraint}` : ""}
                  </span>
                </div>
              ))}
              <div className="metric-card">
                <div>全约束通过 <b>{String(result.metrics.macro_pass)}</b></div>
                <div>细约束通过率 <b>{String(result.metrics.micro_pass_rate)}</b></div>
                <div>突发情报揭露 <b>{String(result.metrics.dynamic_clue_voiced)}</b></div>
                <div>发言熵 <b>{String(result.metrics.participation_entropy)}</b></div>
                <div>复读率 <b>{String(result.metrics.adjacent_repeat_rate)}</b></div>
                <div>主持插话 <b>{String(result.metrics.moderator_interventions)}</b></div>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
