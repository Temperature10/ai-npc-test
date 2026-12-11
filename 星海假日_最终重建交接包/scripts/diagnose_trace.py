"""Locate and characterise invalid bytes in a trace file."""
from __future__ import annotations

import json
import sys
from pathlib import Path

path = Path(sys.argv[1] if len(sys.argv) > 1 else "results/frozen_traces/traces/episodes.jsonl")
raw = path.read_bytes()
print(f"file: {path}  {len(raw) / 1e6:.2f} MB")

try:
    raw.decode("utf-8")
    print("whole file decodes cleanly as UTF-8")
except UnicodeDecodeError as exc:
    start = max(0, exc.start - 60)
    end = min(len(raw), exc.end + 60)
    print(f"first bad byte at {exc.start}: {raw[exc.start:exc.end]!r} ({exc.reason})")
    print("context bytes:", raw[start:end])
    print("context text :", raw[start:end].decode("utf-8", errors="replace"))

good = bad = 0
bad_lines: list[int] = []
for index, line in enumerate(raw.split(b"\n")):
    if not line.strip():
        continue
    try:
        json.loads(line.decode("utf-8"))
        good += 1
    except (UnicodeDecodeError, json.JSONDecodeError):
        bad += 1
        bad_lines.append(index)
print(f"lines: {good} parse cleanly, {bad} broken -> {bad_lines[:10]}")
