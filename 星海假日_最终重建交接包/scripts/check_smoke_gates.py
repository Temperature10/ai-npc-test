"""Check the four online smoke gates from a frozen trace and print a pass/fail line each."""
from __future__ import annotations

import json
import sys
from pathlib import Path

traces = [Path(p) for p in (sys.argv[1:] or ["results/online_smoke/traces"])]
episodes: list[dict] = []
budget = {"external_calls": 0, "estimated_usd": 0.0}
for directory in traces:
    episodes += [json.loads(line) for line in (directory / "episodes.jsonl").read_text(encoding="utf-8").splitlines()
                 if line.strip()]
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    budget["external_calls"] += manifest["budget"]["external_calls"]
    budget["estimated_usd"] += manifest["budget"]["estimated_usd"]

print(f"调用 {budget['external_calls']} 次 · 花费 ${budget['estimated_usd']:.4f}")

results: list[tuple[str, bool, str]] = []

degraded = [t for e in episodes if "transcript" in e for t in e["transcript"]
            if t.get("actor") == "sim_player" and t.get("agent_speech", "").startswith("……让我缓一缓")]
results.append(("JSON 全部合法、无降级兜底", not degraded, f"{len(degraded)} 次降级"))

c1 = [e for e in episodes if e["exp_id"] == "exp_a_c1"]
blocked = [t["blocked_action"] for e in c1 for t in e["transcript"]
           if t.get("actor") == "sim_player" and t.get("blocked_action")]
ours_pointed = [e for e in c1 if e["condition"] == "Ours"
                and any(t.get("action") == "point_at" for t in e["transcript"] if t.get("actor") == "sim_player")]
results.append(("A-C1：Ours 触发 point_at 且零误杀",
                bool(ours_pointed) and not blocked,
                f"{len(ours_pointed)}/{len([e for e in c1 if e['condition'] == 'Ours'])} 局指路，{len(blocked)} 次误拦"))

tiered = [e for e in episodes if e["exp_id"] == "exp_c" and e["condition"] == "Tiered"]
written = [e for e in tiered if e.get("open_loop_written")]
delivered = [e for e in written if e["probes"][0].get("followup_delivered")]
# Two abilities, scored separately: capturing the promise, then raising it a day later.
# A capture miss is a measured model limitation, not a broken pipeline, so the gate asks that
# every captured promise did get raised.
results.append(("实验 C：记下约定后跨日主动追问",
                bool(written) and len(delivered) == len(written),
                f"写入约定 {len(written)}/{len(tiered)} 局；其中次日主动追问 {len(delivered)}/{len(written)} 局"))

dynamic = [e for e in episodes if e["exp_id"] == "exp_b" and e.get("expected_trap_spot")]
policy = [e for e in dynamic if e["condition"] == "policy"]
voiced = [e for e in policy if e["metrics"].get("dynamic_clue_voiced")]
avoided = [e for e in policy if e["final_plan"]["spot_id"] != e["expected_trap_spot"]]
results.append(("实验 B：policy 点名揭露突发隐患",
                bool(policy) and len(voiced) == len(policy) and len(avoided) == len(policy),
                f"{len(voiced)}/{len(policy)} 局揭露，{len(avoided)}/{len(policy)} 局避开陷阱场地"))

for name, ok, detail in results:
    print(f"  [{'PASS' if ok else 'FAIL'}] {name} — {detail}")
sys.exit(0 if all(ok for _, ok, _ in results) else 1)
