"""Inspect an online smoke trace: scratchpad writes, follow-ups, roundtable disclosure."""
from __future__ import annotations

import json
import sys
from pathlib import Path

path = Path(sys.argv[1] if len(sys.argv) > 1 else "results/online_smoke/traces/episodes.jsonl")
episodes = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]

print("== exp_c scratchpad writes")
for episode in episodes:
    if episode["exp_id"] != "exp_c":
        continue
    print(f"  {episode['condition']:<10} warmup={episode['warmup_turns']} "
          f"change_patch={json.dumps(episode['change_patch'], ensure_ascii=False)}")
    probe = episode["probes"][0]
    print(f"      scratchpad now: {json.dumps(probe['scratchpad'], ensure_ascii=False)[:220]}")

print("== exp_b transcripts")
for episode in episodes:
    if episode["exp_id"] != "exp_b":
        continue
    print(f"  --- {episode['scenario_id']} {episode['condition']} -> {episode['final_plan']['spot_id']} "
          f"cost={episode['final_plan']['per_person_cost']} macro={episode['metrics']['macro_pass']}")
    for turn in episode["turns"]:
        if turn["role_type"] == "vote":
            continue
        print(f"     [{turn['turn']}] {turn['speaker']}: {turn['speech'][:92]}")
    for vote in episode["votes"]:
        if vote["violated_constraint"]:
            print(f"     VIOLATION {vote['agent_id']}: {vote['violated_constraint']}")
