import { useEffect, useState } from "react";

import { api } from "../api";
import type { BoardSnapshot, PlanChoice } from "../types";

const tagNames: Record<string, string> = {
  humid: "潮湿", rushed: "行程匆忙", rush: "行程匆忙", tea: "品茶", photo: "摄影", luxury: "奢华",
  quiet: "安静", relaxed: "休闲", ruins: "古迹", crowded: "拥挤", smoky: "烟熏", dry: "干燥",
};

export function ConstraintBoard({ board, finalPlan }: { board: BoardSnapshot; finalPlan?: PlanChoice }) {
  const [labels, setLabels] = useState<Record<string, string>>({});
  useEffect(() => {
    let mounted = true;
    api.menu().then((menu) => {
      const choices = [...menu.spots, ...menu.budgets, ...menu.activities];
      if (mounted) setLabels(Object.fromEntries(choices.map(({ id, label }) => [id, label])));
    }).catch(() => undefined);
    return () => { mounted = false; };
  }, []);
  const describe = (plan: PlanChoice) => [
    plan.spot_label || labels[plan.spot_id] || plan.spot_id,
    plan.budget_label || labels[plan.budget_tier] || plan.budget_tier,
    plan.activity_label || labels[plan.activity_id] || plan.activity_id,
  ].join(" · ");
  const facts = board.discovered_constraints;
  const draft = board.draft_plan;
  const groups = facts.required_any ?? facts.must_tags?.map(tag => [tag]) ?? [];
  return <aside className="constraint-board" aria-label="帕姆的公共约束小黑板">
    <h4>帕姆的公共约束小黑板</h4>
    <dl>
      <dt>已公开的条件</dt>
      <dd className="board-facts">
        {facts.max_budget != null && <span>人均 ≤ {facts.max_budget} 币</span>}
        {facts.min_quality != null && <span>品质 ≥ {facts.min_quality} 档</span>}
        {groups.map(group => <span key={group.join("|")}>满足其一：{group.map(tag => tagNames[tag] ?? tag).join(" / ")}</span>)}
        {facts.forbid_tags?.map(tag => <span key={tag}>避开{tagNames[tag] ?? tag}</span>)}
        {facts.max_budget == null && facts.min_quality == null && !groups.length &&
          !facts.forbid_tags?.length && <span>尚未公开</span>}
      </dd>
      {draft && <>
        <dt>试探草案</dt><dd>{describe(draft)}</dd>
      </>}
      {Object.entries(board.eliminated_spots).map(([spot, reason]) => <div key={spot}>
        <dt>已否决的地点</dt>
        <dd><del>{labels[spot] || spot}</del><br />{reason}</dd>
      </div>)}
      {finalPlan && <><dt>提交表决的终案</dt><dd>{describe(finalPlan)}</dd></>}
    </dl>
  </aside>;
}
