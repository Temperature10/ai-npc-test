"""Benchmark entry point.

    python eval/run_benchmark.py --exp all --seeds 42,2026,7 --max-usd 0
    python eval/run_benchmark.py --replay-traces --traces-dir <dir> --out-dir <dir>
"""
from __future__ import annotations

import argparse
import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.budget import BudgetExceeded, BudgetLedger  # noqa: E402
from backend.config import load_llm_config  # noqa: E402
from backend.llm_client import LLMClient  # noqa: E402
from eval.course_report import build_report  # noqa: E402
from eval.experiments import exp_a_c1, exp_a_core, exp_b, exp_c, exp_d, exp_e  # noqa: E402
from eval.tracefile import TraceWriter, build_manifest, read_episodes, write_manifest  # noqa: E402

EXPERIMENTS = ("a_core", "a_c1", "b", "c", "d", "e")
SMOKE_B_CASES = ("B01", "B05")        # one static baseline + one hidden-hazard case
SMOKE_A_C1_CASES = ("C1_H01", "C1_H09")  # one static paraphrase + one relocated event
A_CONDITIONS = ["B0_scripted", "B1_static", "B2_unfiltered", "Ours"]
B_MODES = ["none", "rule", "policy"]
C_CONDITIONS = ["Window8", "Naive-RAG", "Tiered"]
D_CONDITIONS = ["Raw-LLM", "v1", "v2", "v3"]
E_CONDITIONS = ["Pure-LLM Tick", "Ours Hybrid"]


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Starsea Holiday benchmark runner")
    parser.add_argument("--exp", default="all", help="all | a_core,a_c1,b,c,d,e")
    parser.add_argument("--seeds", default="42", help="comma separated seeds")
    parser.add_argument("--max-usd", type=float, default=0.0, help="hard ceiling for online spend")
    parser.add_argument("--smoke", action="store_true", help="tiny subset for an online smoke test")
    parser.add_argument("--traces-dir", default=None)
    parser.add_argument("--out-dir", default=None)
    parser.add_argument("--replay-traces", action="store_true", help="recompute every table from frozen traces")
    parser.add_argument("--ablations", action="store_true", help="add the single-switch A ablations")
    parser.add_argument("--include-dev", action="store_true", help="also run the dev splits")
    parser.add_argument("--online-window-seconds", type=float, default=60.0,
                        help="experiment E wall-clock window when running against a real API")
    parser.add_argument("--online-timeout", type=float, default=30.0,
                        help="per-call timeout for online runs (the live game keeps its 5 s rule)")
    return parser.parse_args(argv)


def resolve_experiments(spec: str) -> list[str]:
    if spec.strip().lower() == "all":
        return list(EXPERIMENTS)
    names = [part.strip().lower() for part in spec.split(",") if part.strip()]
    unknown = [n for n in names if n not in EXPERIMENTS]
    if unknown:
        raise SystemExit(f"unknown experiment(s): {unknown}; choose from {EXPERIMENTS}")
    return names


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    run_id = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
    traces_dir = Path(args.traces_dir) if args.traces_dir else ROOT / "results" / "local" / run_id / "traces"
    out_dir = Path(args.out_dir) if args.out_dir else traces_dir.parent / "report"

    if args.replay_traces:
        started = time.perf_counter()
        episodes = read_episodes(traces_dir / "episodes.jsonl")
        report = build_report(episodes, out_dir)
        elapsed = time.perf_counter() - started
        print(f"[replay] {len(episodes)} episodes -> {len(report['tables'])} CSV, "
              f"{len(report['figures'])} figures in {elapsed:.3f}s")
        print(f"[replay] out: {out_dir}")
        if elapsed > 3.0:
            print(f"[replay] WARNING: {elapsed:.3f}s exceeds the 3 s offline gate")
        return 0

    seeds = [int(s) for s in args.seeds.split(",") if s.strip()]
    experiments = resolve_experiments(args.exp)
    config = load_llm_config()
    config.max_usd = args.max_usd
    if not config.is_mock:
        # Measure slow replies instead of swapping in the degraded fallback line.
        config.timeout_seconds = max(config.timeout_seconds, args.online_timeout)
    shared_ledger = BudgetLedger(max_usd=args.max_usd,
                                 input_usd_per_million=config.input_usd_per_million,
                                 output_usd_per_million=config.output_usd_per_million)

    def client_factory() -> LLMClient:
        # Each episode gets its own ledger so the CSV reports per-episode cost, while the
        # parent ledger enforces one run-wide ceiling.
        return LLMClient(config, shared_ledger.child())

    writer = TraceWriter(traces_dir / "episodes.jsonl")
    started = time.perf_counter()
    counts: dict[str, int] = {}
    splits = ("heldout", "dev") if args.include_dev else ("heldout",)
    stream = _Streamer(writer, counts, shared_ledger, started)

    try:
        if "a_core" in experiments:
            exp_a_core.run(A_CONDITIONS + (["Ours-noRAG", "Ours-noFilter"] if args.ablations else []),
                           seeds, limit=2 if args.smoke else None, client_factory=client_factory,
                           on_episode=stream)
            _done("exp_a_core", counts, shared_ledger)
        if "a_c1" in experiments:
            exp_a_c1.run(A_CONDITIONS + (["Ours-noRAG", "Ours-noFilter"] if args.ablations else []),
                         seeds, splits=splits + (("stress",) if not args.smoke else ()),
                         only=SMOKE_A_C1_CASES if args.smoke else None,
                         client_factory=client_factory, on_episode=stream)
            _done("exp_a_c1", counts, shared_ledger)
        if "b" in experiments:
            # A smoke subset must contain a dynamic-incident case, otherwise the disclosure
            # criterion is never exercised.
            exp_b.run(B_MODES, seeds, only=SMOKE_B_CASES if args.smoke else None,
                      client_factory=client_factory, on_episode=stream)
            _done("exp_b", counts, shared_ledger)
        if "c" in experiments:
            exp_c.run(C_CONDITIONS, seeds, limit=1 if args.smoke else None,
                      warmup_limit=12 if args.smoke else None, client_factory=client_factory,
                      on_episode=stream)
            _done("exp_c", counts, shared_ledger)
        if "d" in experiments:
            exp_d.run(D_CONDITIONS, seeds, splits=splits, limit=4 if args.smoke else None,
                      client_factory=client_factory, on_episode=stream)
            _done("exp_d", counts, shared_ledger)
        if "e" in experiments:
            online = not config.is_mock
            exp_e.run(E_CONDITIONS, seeds[:1] if args.smoke else seeds,
                      planned_ticks=300 if online else None,
                      duration_seconds=args.online_window_seconds if online else None,
                      client_factory=client_factory, on_episode=stream)
            _done("exp_e", counts, shared_ledger)
        status = "complete"
    except BudgetExceeded as exc:
        # Hitting the ceiling is a planned stop, not a crash: keep the partial traces and still
        # build the tables, so a long run never ends with nothing to look at.
        status = f"budget_stopped: {exc}"
        print(f"[run] 预算熔断，已停止并保留部分轨迹：{exc}")
    except Exception as exc:  # keep partial traces and say so in the manifest
        status = f"failed: {type(exc).__name__}: {exc}"
        raise
    finally:
        writer.close()
        manifest = build_manifest(
            run_id=run_id,
            args={"exp": args.exp, "seeds": seeds, "max_usd": args.max_usd, "smoke": args.smoke,
                  "provider": config.provider, "model": config.model, "ablations": args.ablations,
                  "splits": list(splits)},
            episodes=writer.count, status=status,
            extra={"episode_counts": counts, "budget": shared_ledger.summary(),
                   "elapsed_s": round(time.perf_counter() - started, 3)})
        write_manifest(traces_dir / "manifest.json", manifest)

    report = build_report(read_episodes(traces_dir / "episodes.jsonl"), out_dir)
    elapsed = time.perf_counter() - started
    print(f"[run] {writer.count} episodes {counts} status={status}")
    print(f"[run] provider={config.provider} external_calls={shared_ledger.external_calls} "
          f"spend=${shared_ledger.total_usd:.4f} elapsed={elapsed:.1f}s")
    print(f"[run] traces: {traces_dir}")
    print(f"[run] report: {out_dir}")
    for name, rows in report["summaries"].items():
        print(f"  -- {name}: {len(rows)} summary rows")
    return 0


class _Streamer:
    """Write each episode the moment it finishes.

    A multi-hour run should show progress and survive an interruption with everything completed
    so far already on disk.
    """

    def __init__(self, writer: TraceWriter, counts: dict[str, int], ledger: BudgetLedger,
                 started: float, every: int = 10) -> None:
        self.writer = writer
        self.counts = counts
        self.ledger = ledger
        self.started = started
        self.every = every

    def __call__(self, episode: dict) -> None:
        self.writer.write(episode)
        self.writer._handle.flush()
        exp_id = episode["exp_id"]
        self.counts[exp_id] = self.counts.get(exp_id, 0) + 1
        total = self.writer.count
        if total % self.every == 0:
            elapsed = time.perf_counter() - self.started
            print(f"  [{exp_id}] {self.counts[exp_id]} 局 · 累计 {total} 局 · "
                  f"{self.ledger.external_calls} 次调用 · ${self.ledger.total_usd:.4f} · "
                  f"{elapsed / 60:.1f} 分钟", flush=True)


def _done(exp_id: str, counts: dict[str, int], ledger: BudgetLedger) -> None:
    print(f"  == {exp_id} 完成：{counts.get(exp_id, 0)} 局，累计 ${ledger.total_usd:.4f}", flush=True)


if __name__ == "__main__":
    raise SystemExit(main())
