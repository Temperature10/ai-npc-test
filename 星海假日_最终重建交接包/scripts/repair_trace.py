"""Repair a torn trace file and report exactly which episodes are missing.

    python scripts/repair_trace.py results/frozen_traces/traces

Rewrites episodes.jsonl from every record that still parses (keeping a .corrupt backup) and
prints the (exp_id, scenario_id, condition, seed) keys that need re-running.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend import world_data  # noqa: E402
from eval.run_benchmark import A_CONDITIONS, B_MODES, C_CONDITIONS, D_CONDITIONS, E_CONDITIONS  # noqa: E402
from eval.tracefile import TraceWriter, read_episodes  # noqa: E402

SEEDS = [42, 2026, 7]


def key(episode: dict) -> tuple:
    return (episode["exp_id"], episode["scenario_id"], episode["condition"], episode["seed"])


def expected_keys() -> set[tuple]:
    out: set[tuple] = set()
    for case in world_data.benchmark("exp_a_spatial")["cases"]:
        for condition in A_CONDITIONS:
            for seed in SEEDS:
                out.add(("exp_a_core", case["id"], condition, seed))
    for case in world_data.benchmark("exp_a_c1_routes")["cases"]:
        if case["split"] not in {"heldout", "stress"}:
            continue
        for condition in A_CONDITIONS:
            for seed in SEEDS:
                out.add(("exp_a_c1", case["id"], condition, seed))
    for case in world_data.benchmark("exp_b_roundtable")["cases"]:
        for mode in B_MODES:
            for seed in SEEDS:
                out.add(("exp_b", case["id"], mode, seed))
    for case in world_data.benchmark("exp_c_longchat")["cases"]:
        for condition in C_CONDITIONS:
            for seed in SEEDS:
                out.add(("exp_c", case["id"], condition, seed))
    for case in world_data.benchmark("exp_d_negotiation")["cases"]:
        if case["split"] != "heldout":
            continue
        for condition in D_CONDITIONS:
            for seed in (SEEDS if condition == "Raw-LLM" else SEEDS[:1]):
                out.add(("exp_d", case["id"], condition, seed))
    for condition in E_CONDITIONS:
        for seed in SEEDS:
            out.add(("exp_e", "E01", condition, seed))
    return out


def main() -> int:
    traces = Path(sys.argv[1] if len(sys.argv) > 1 else "results/frozen_traces/traces")
    source = traces / "episodes.jsonl"
    raw_lines = [line for line in source.read_bytes().split(b"\n") if line.strip()]
    episodes = read_episodes(source, strict=False)
    print(f"原始行数 {len(raw_lines)}，可用 episode {len(episodes)}")

    backup = source.with_suffix(".jsonl.corrupt")
    if not backup.exists():
        backup.write_bytes(source.read_bytes())
        print(f"原始文件已备份到 {backup.name}")

    seen: dict[tuple, dict] = {}
    for episode in episodes:
        seen[key(episode)] = episode
    writer = TraceWriter(source)
    for item in sorted(seen.values(), key=lambda e: (e["exp_id"], e["scenario_id"], e["condition"], e["seed"])):
        writer.write(item)
    writer.close()
    print(f"已重写 {writer.count} 条干净记录")

    missing = sorted(expected_keys() - set(seen))
    print(f"缺失 {len(missing)} 局：")
    by_exp: dict[str, list[tuple]] = {}
    for item in missing:
        by_exp.setdefault(item[0], []).append(item)
    for exp_id, items in by_exp.items():
        print(f"  {exp_id}: {len(items)} -> {[(i[1], i[2], i[3]) for i in items]}")
    (traces / "missing.json").write_text(json.dumps(missing, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
