"""Show which exp_c probes missed, for a given condition and metric.

    python scripts/inspect_metric.py <trace.jsonl> Tiered current
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

path = Path(sys.argv[1])
condition = sys.argv[2] if len(sys.argv) > 2 else "Tiered"
metric = sys.argv[3] if len(sys.argv) > 3 else "current"

hit = 0
misses: list[tuple[str, str, str]] = []
for line in path.read_text(encoding="utf-8").splitlines():
    if not line.strip():
        continue
    episode = json.loads(line)
    if episode.get("exp_id") != "exp_c" or episode.get("condition") != condition:
        continue
    for probe in episode["probes"]:
        if probe["metric"] != metric:
            continue
        if probe["expected"] and probe["expected"] in probe["speech"]:
            hit += 1
        else:
            misses.append((episode["scenario_id"], probe["expected"], probe["speech"]))

print(f"{condition} / {metric}: 命中 {hit}，未命中 {len(misses)}")
for scenario, expected, speech in misses[:8]:
    print(f"  {scenario} 期望[{expected}]")
    print(f"      实答: {speech[:110]}")
