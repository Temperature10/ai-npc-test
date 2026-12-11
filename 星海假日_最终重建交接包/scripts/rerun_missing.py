"""Re-run only the episodes listed in missing.json and append them to the trace.

    python scripts/rerun_missing.py results/frozen_traces/traces --max-usd 0.50

Used after repair_trace.py so an interrupted or torn long run costs minutes instead of hours.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.budget import BudgetLedger  # noqa: E402
from backend.config import load_llm_config  # noqa: E402
from backend.llm_client import LLMClient  # noqa: E402
from backend import world_data  # noqa: E402
from eval.experiments import exp_a_c1, exp_a_core, exp_b, exp_c, exp_d, exp_e  # noqa: E402
from eval.tracefile import TraceWriter  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("traces", nargs="?", default="results/frozen_traces/traces")
    parser.add_argument("--max-usd", type=float, default=0.50)
    args = parser.parse_args()

    traces = Path(args.traces)
    missing = [tuple(item) for item in json.loads((traces / "missing.json").read_text(encoding="utf-8"))]
    if not missing:
        print("没有需要补跑的 episode")
        return 0

    config = load_llm_config()
    config.max_usd = args.max_usd
    config.timeout_seconds = max(config.timeout_seconds, 30.0)
    ledger = BudgetLedger(max_usd=args.max_usd,
                          input_usd_per_million=config.input_usd_per_million,
                          output_usd_per_million=config.output_usd_per_million)

    def client() -> LLMClient:
        return LLMClient(config, ledger.child())

    case_of = {
        "exp_a_core": {c["id"]: c for c in world_data.benchmark("exp_a_spatial")["cases"]},
        "exp_a_c1": {c["id"]: c for c in world_data.benchmark("exp_a_c1_routes")["cases"]},
        "exp_b": {c["id"]: c for c in world_data.benchmark("exp_b_roundtable")["cases"]},
        "exp_c": {c["id"]: c for c in world_data.benchmark("exp_c_longchat")["cases"]},
        "exp_d": {c["id"]: c for c in world_data.benchmark("exp_d_negotiation")["cases"]},
    }

    writer = TraceWriter(traces / "episodes.jsonl", append=True)
    for exp_id, scenario_id, condition, seed in missing:
        if exp_id == "exp_a_core":
            episode = exp_a_core.run_case(case_of[exp_id][scenario_id], condition, seed, client=client())
        elif exp_id == "exp_a_c1":
            episode = exp_a_c1.run_case(case_of[exp_id][scenario_id], condition, seed, client=client())
        elif exp_id == "exp_b":
            episode = exp_b.run_case(case_of[exp_id][scenario_id], condition, seed, client=client())
        elif exp_id == "exp_c":
            episode = exp_c.run_case(case_of[exp_id][scenario_id], condition, seed, client=client())
        elif exp_id == "exp_d":
            episode = exp_d.run_case(case_of[exp_id][scenario_id], condition, seed, client=client())
        elif exp_id == "exp_e":
            online = not config.is_mock
            episode = exp_e.run_case(world_data.benchmark("exp_e_efficiency")["cases"][0], condition, seed,
                                     client=client(), planned_ticks=300 if online else None,
                                     duration_seconds=60.0 if online else None)
        else:
            raise SystemExit(f"unknown exp_id {exp_id}")
        writer.write(episode)
        print(f"  补跑 {exp_id} {scenario_id} {condition} seed={seed} · 累计 ${ledger.total_usd:.4f}", flush=True)
    writer.close()
    print(f"补跑完成 {writer.count} 局，调用 {ledger.external_calls} 次，花费 ${ledger.total_usd:.4f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
