"""Merge trace files, newest wins per (exp_id, scenario_id, condition, seed).

    python scripts/merge_traces.py <target.jsonl> <extra.jsonl> [...]

Used to fold a corrected re-run of one experiment back into the frozen trace.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from eval.tracefile import TraceWriter, read_episodes  # noqa: E402


def key(episode: dict) -> tuple:
    return (episode["exp_id"], episode["scenario_id"], episode["condition"], episode["seed"])


def main() -> int:
    target = Path(sys.argv[1])
    extras = [Path(p) for p in sys.argv[2:]]
    merged: dict[tuple, dict] = {}
    for episode in read_episodes(target, strict=False):
        merged[key(episode)] = episode
    base = len(merged)
    replaced = added = 0
    for extra in extras:
        for episode in read_episodes(extra, strict=False):
            if key(episode) in merged:
                replaced += 1
            else:
                added += 1
            merged[key(episode)] = episode

    writer = TraceWriter(target)
    for episode in sorted(merged.values(),
                          key=lambda e: (e["exp_id"], e["scenario_id"], e["condition"], e["seed"])):
        writer.write(episode)
    writer.close()
    print(f"原有 {base} 局；覆盖 {replaced} 局，新增 {added} 局；合并后 {writer.count} 局")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
