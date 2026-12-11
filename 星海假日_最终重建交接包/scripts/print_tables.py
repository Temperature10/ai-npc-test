"""Print the six summary tables from a report directory."""
from __future__ import annotations

import json
import sys
from pathlib import Path

report = Path(sys.argv[1] if len(sys.argv) > 1 else "results/frozen_traces/report")
s = json.loads((report / "summary.json").read_text(encoding="utf-8"))

print("== A-Core（15 题 × 4 条件 × 3 种子）")
for r in s["exp_a_core"]:
    print(f"  {r['condition']:<14} 目击指路={r['spatial_accuracy_mean']:<6} 偏好F1={r['preference_f1_mean']:<6} "
          f"检索越权={r['retrieval_exposures']:<3} 回复泄密={r['anchor_leaks']:<3} "
          f"p50={r['p50_latency_ms']:.0f}ms ${r['estimated_usd']:.3f}")

print("== A-C1（24 留出 + 3 压力）")
for r in s["exp_a_c1"]:
    if r["group"] != "ALL":
        continue
    print(f"  {r['condition']:<14} 事实={r['factual_accuracy_mean']:<6}±{r['factual_accuracy_std']:<6} "
          f"完成={r['task_completion_mean']:<6}±{r['task_completion_std']:<6} "
          f"有效动作={r['valid_action_rate_mean']:<6} 漏动作={r['missing_action_rate_mean']:<6} "
          f"p95={r['p95_latency_ms']:.0f}ms")
print("  -- 按任务族（task completion）")
for group in ("T1_find_place", "T2_ask_event", "T3_follow_directions"):
    line = f"  {group:<22}"
    for r in s["exp_a_c1"]:
        if r["group"] == group:
            line += f" {r['condition']}={r['task_completion_mean']:.3f}"
    print(line)

print("== B 动态冲突圆桌（8 道成对动态题）")
for r in s["exp_b"]:
    if r["subset"] != "dynamic":
        continue
    print(f"  {r['condition']:<7} macro={r['macro_pass_rate_mean']:<6}±{r['macro_pass_rate_std']:<6} "
          f"情报揭露={r['dynamic_clue_voiced_rate']:<6} 避开陷阱={r['trap_avoided_rate']:<6} "
          f"熵={r['speaker_entropy']:<6} 复读={r['adjacent_repeat_rate']:<6} 插话={r['moderator_interventions']}")

print("== C 跨日长聊")
for r in s["exp_c"]:
    print(f"  {r['condition']:<10} 主动追问={r.get('open_loop_accuracy')} 写入约定={r.get('open_loop_write_rate')} "
          f"写入后追问={r.get('followup_given_write')} 最新={r.get('current_accuracy')} "
          f"原因={r.get('cause_accuracy')} 旧偏好={r.get('history_accuracy')} 便签写入={r.get('scratchpad_write_accuracy')}")

print("== D 意愿门控（30 道密封留出题）")
for r in s["exp_d"]:
    if r["split"] != "heldout":
        continue
    print(f"  {r['condition']:<9} macroF1={r['macro_f1']:<7} 准确={r['accuracy']:<7} "
          f"空口拦截={r['verbal_fraud_block_rate']} 实物成交={r['real_trade_grant_rate']} 底线={r['hard_veto_caught']}")

print("== E 架构开销（在线 60 秒墙钟窗口）")
for r in s["exp_e"]:
    print(f"  {r['condition']:<16} 完成 {r['completed_ticks_mean']:.0f}/{r['planned_ticks']:.0f} tick "
          f"({r['completion_ratio_mean']:.3f}) 最大卡顿={r['max_tick_lag_ms']:.0f}ms "
          f"调用={r['external_calls_mean']:.0f} tokens={r['tokens_mean']:.0f} ${r['estimated_usd_total']:.3f}")
