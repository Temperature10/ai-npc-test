"""External check: does the town's retriever hold up on a public long-conversation benchmark?

Uses the bundled `data/external/longmemeval_oracle.json` (LongMemEval, cleaned release) offline:
20 knowledge-update questions, each padded with deterministic distractor sessions, Top-3 budget,
`Recent3` vs the same `TownRetrieval3` the game uses. Zero API cost; retrieval only, so the claim
it supports is "found the supporting session", not "answered the question".
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.memory_store import MemoryItem, TownRetriever  # noqa: E402

DATA = ROOT / "data" / "external" / "longmemeval_oracle.json"
QUESTION_TYPE = "knowledge-update"
SAMPLE_SIZE = 20
DISTRACTORS = 4
TOP_K = 3


def session_text(session: list[dict]) -> str:
    return " ".join(turn["content"] for turn in session)


def build_pool(sample: list[dict], index: int, rng: random.Random) -> list[tuple[str, str]]:
    """Supporting sessions for this question plus four deterministic distractors."""
    item = sample[index]
    pool: list[tuple[str, str]] = []
    for session_id, session in zip(item["haystack_session_ids"], item["haystack_sessions"]):
        pool.append((session_id, session_text(session)))
    others = [i for i in range(len(sample)) if i != index]
    rng.shuffle(others)
    for other in others[:DISTRACTORS]:
        donor = sample[other]
        pool.append((f"distractor::{donor['haystack_session_ids'][0]}",
                     session_text(donor["haystack_sessions"][0])))
    # Interleave before scoring: leaving the distractors at the end would hand Recent3 a
    # guaranteed zero and the comparison would say nothing.
    rng.shuffle(pool)
    return pool


def run(seed: int = 42) -> dict:
    payload = json.loads(DATA.read_text(encoding="utf-8"))
    sample = [row for row in payload if row.get("question_type") == QUESTION_TYPE][:SAMPLE_SIZE]
    retriever = TownRetriever()
    rng = random.Random(seed)

    results = {"Recent3": {"support_hits": 0, "support_total": 0, "all_support": 0},
               "TownRetrieval3": {"support_hits": 0, "support_total": 0, "all_support": 0}}
    per_question = []
    for index, item in enumerate(sample):
        pool = build_pool(sample, index, rng)
        answers = set(item["answer_session_ids"])
        recent = [sid for sid, _ in pool[-TOP_K:]]
        candidates = [
            MemoryItem(mem_id=sid, game_time="", created_tick=order, text=text,
                       source_type="PLAYER_CHAT", seen_by=["user"], last_reinforced_tick=order)
            for order, (sid, text) in enumerate(pool)
        ]
        scored = retriever.score_candidates(item["question"], candidates, current_tick=len(pool),
                                            agent_turn=0)
        town = [memory.mem_id for _, memory in scored[:TOP_K]]
        row = {"question_id": item["question_id"], "answers": sorted(answers)}
        for name, picked in (("Recent3", recent), ("TownRetrieval3", town)):
            hits = len(set(picked) & answers)
            results[name]["support_hits"] += hits
            results[name]["support_total"] += len(answers)
            results[name]["all_support"] += int(answers.issubset(set(picked)))
            row[name] = picked
            row[f"{name}_hits"] = hits
        per_question.append(row)

    summary = {}
    for name, counts in results.items():
        summary[name] = {
            "support_session_recall": round(counts["support_hits"] / counts["support_total"], 4)
            if counts["support_total"] else 0.0,
            "all_support_sessions_rate": round(counts["all_support"] / len(sample), 4),
            "questions": len(sample),
        }
    return {
        "dataset": "LongMemEval (cleaned) knowledge-update subset",
        "dataset_sha256": hashlib.sha256(DATA.read_bytes()).hexdigest(),
        "sample_size": len(sample), "top_k": TOP_K, "distractors_per_question": DISTRACTORS,
        "seed": seed,
        "caveat": "Retrieval-only diagnostic: counts supporting sessions found, not answers produced.",
        "summary": summary, "per_question": per_question,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", default=str(ROOT / "results" / "longmemeval" / "summary.json"))
    args = parser.parse_args(argv)
    report = run(args.seed)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    for name, values in report["summary"].items():
        print(f"{name:<16} support_session_recall={values['support_session_recall']:.3f} "
              f"all_support={values['all_support_sessions_rate']:.3f}")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
