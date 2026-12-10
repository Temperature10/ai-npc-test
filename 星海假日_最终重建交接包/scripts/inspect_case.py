"""Dump one episode in full: python scripts/inspect_case.py <trace.jsonl> <scenario_id> [condition]"""
from __future__ import annotations

import json
import sys
from pathlib import Path

path = Path(sys.argv[1])
scenario = sys.argv[2]
condition = sys.argv[3] if len(sys.argv) > 3 else None

for line in path.read_text(encoding="utf-8").splitlines():
    episode = json.loads(line)
    if episode.get("scenario_id") != scenario:
        continue
    if condition and episode.get("condition") != condition:
        continue
    print(f"=== {episode['exp_id']} {scenario} {episode['condition']}")
    if episode["exp_id"] == "exp_c":
        for probe in episode["probes"]:
            print(f"  [{probe['metric']}/{probe['branch']}] Q={probe['question']}")
            print(f"     期望: {probe['expected']}")
            print(f"     回答: {probe['speech']}")
            print(f"     prompted={probe['followup_prompted']} delivered={probe['followup_delivered']}")
    elif episode["exp_id"] == "exp_b":
        print(f"  final={episode['final_plan']['spot_id']} cost={episode['final_plan']['per_person_cost']} "
              f"tags={episode['final_plan']['tags']}")
        for turn in episode["turns"]:
            print(f"  [{turn['turn']}] {turn['speaker']} ({turn['role_type']}): {turn['speech']}")
        for vote in episode["votes"]:
            print(f"  VOTE {vote['agent_id']}: model={vote['model_approve']} engine={vote['approve']} "
                  f"violated={vote['violated_constraint']}")
    else:
        for entry in episode.get("transcript", []):
            print("  ", json.dumps(entry, ensure_ascii=False)[:400])
