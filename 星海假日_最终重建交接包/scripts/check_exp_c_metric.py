"""Confirm the decomposed open-loop metrics are recorded (offline mock)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval.course_report import build_report  # noqa: E402
from eval.experiments import exp_c  # noqa: E402

episodes = exp_c.run(["Tiered", "Window8"], [42], limit=1)
for episode in episodes:
    print(f"{episode['condition']:<10} open_loop_written={episode['open_loop_written']} "
          f"promise_patch={episode['promise_patch']}")
report = build_report(episodes, Path("results/tmp_c"))
for row in report["summaries"]["exp_c"]:
    print({k: v for k, v in row.items() if "loop" in k or k == "condition"})
