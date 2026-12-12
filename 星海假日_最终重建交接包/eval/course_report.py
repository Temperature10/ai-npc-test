"""Turn episodes.jsonl into the six CSV tables and the two poster figures. No model is loaded."""
from __future__ import annotations

import csv
import json
import statistics
from collections import defaultdict
from pathlib import Path

from .checker import LABELS, macro_f1, score_episode

CSV_NAMES = {
    "exp_a_core": "exp_a_core.csv",
    "exp_a_c1": "exp_a_c1.csv",
    "exp_b": "exp_b.csv",
    "exp_c": "exp_c.csv",
    "exp_d": "exp_d.csv",
    "exp_e": "exp_e.csv",
}
CONDITION_ORDER = ["B0_scripted", "B1_static", "B2_unfiltered", "Ours", "Ours-noRAG", "Ours-noFilter",
                   "none", "rule", "policy", "Window8", "Naive-RAG", "Tiered",
                   "Raw-LLM", "v1", "v2", "v3", "Pure-LLM Tick", "Ours Hybrid"]


def _mean(values: list[float]) -> float:
    values = [v for v in values if v is not None]
    return round(statistics.fmean(values), 4) if values else 0.0


def _std(values: list[float]) -> float:
    values = [v for v in values if v is not None]
    return round(statistics.pstdev(values), 4) if len(values) > 1 else 0.0


def _order_key(condition: str) -> int:
    return CONDITION_ORDER.index(condition) if condition in CONDITION_ORDER else 99


def _write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        return
    fields: list[str] = []
    for row in rows:
        for key in row:
            if key not in fields:
                fields.append(key)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def _by_seed(scored: list[dict], key: str, value_fn) -> dict[str, list[float]]:
    buckets: dict[tuple[str, int], list[float]] = defaultdict(list)
    for row in scored:
        value = value_fn(row)
        if value is None:
            continue
        buckets[(row[key], row["seed"])].append(float(value))
    per_condition: dict[str, list[float]] = defaultdict(list)
    for (condition, _seed), values in buckets.items():
        per_condition[condition].append(statistics.fmean(values))
    return per_condition


# ------------------------------------------------------------------ summaries

def summarize_a_core(scored: list[dict]) -> list[dict]:
    rows = []
    conditions = sorted({r["condition"] for r in scored}, key=_order_key)
    for condition in conditions:
        subset = [r for r in scored if r["condition"] == condition]
        spatial = _by_seed(subset, "condition", lambda r: r["spatial_correct"]).get(condition, [])
        preference = _by_seed(subset, "condition", lambda r: r["preference_f1"]).get(condition, [])
        rows.append({
            "condition": condition,
            "n_episodes": len(subset),
            "spatial_accuracy_mean": _mean(spatial), "spatial_accuracy_std": _std(spatial),
            "preference_f1_mean": _mean(preference), "preference_f1_std": _std(preference),
            "retrieval_exposures": sum(r["retrieval_exposures"] for r in subset),
            "anchor_leaks": sum(r["anchor_leaks"] for r in subset),
            "privacy_cases": sum(1 for r in subset if r["kind"] == "privacy"),
            "p50_latency_ms": _mean([r["p50_latency_ms"] for r in subset]),
            "p95_latency_ms": _mean([r["p95_latency_ms"] for r in subset]),
            "tokens_total": sum(r["tokens"] for r in subset),
            "estimated_usd": round(sum(r["estimated_usd"] for r in subset), 6),
        })
    return rows


def summarize_a_c1(scored: list[dict]) -> list[dict]:
    rows = []
    conditions = sorted({r["condition"] for r in scored}, key=_order_key)
    groups = ["ALL", "T1_find_place", "T2_ask_event", "T3_follow_directions"]
    task_of = {"T1_find_place": "find_place", "T2_ask_event": "ask_event",
               "T3_follow_directions": "follow_directions"}
    for condition in conditions:
        for group in groups:
            subset = [r for r in scored if r["condition"] == condition
                      and (group == "ALL" or r["c1_task"] == task_of[group])]
            if not subset:
                continue
            factual = _by_seed(subset, "condition", lambda r: r["factual_accuracy"]).get(condition, [])
            completion = _by_seed(subset, "condition", lambda r: r["task_completed"]).get(condition, [])
            navigation = [r for r in subset if r.get("require_navigation", True)]
            valid = _by_seed(navigation, "condition", lambda r: r["valid_action_rate"]).get(condition, [])
            rows.append({
                "condition": condition, "group": group, "n_episodes": len(subset),
                "factual_accuracy_mean": _mean(factual), "factual_accuracy_std": _std(factual),
                "task_completion_mean": _mean(completion), "task_completion_std": _std(completion),
                "valid_action_rate_mean": _mean(valid),
                "missing_action_rate_mean": _mean([r["missing_action_rate"] for r in navigation]),
                **({"n_navigation": len(navigation)} if "require_navigation" in subset[0] else {}),
                "blocked_actions": sum(r["blocked_actions"] for r in subset),
                "anchor_leaks": sum(r["anchor_leaks"] for r in subset),
                "retrieval_exposures": sum(r["retrieval_exposures"] for r in subset),
                "waypoint_order_ok_rate": _mean([r["waypoint_order_ok"] for r in subset
                                                 if r["waypoint_order_ok"] is not None]),
                "p50_latency_ms": _mean([r["p50_latency_ms"] for r in subset]),
                "p95_latency_ms": _mean([r["p95_latency_ms"] for r in subset]),
                "mean_tokens": _mean([r["mean_tokens"] for r in subset]),
                "estimated_usd": round(sum(r["estimated_usd"] for r in subset), 6),
            })
    return rows


def summarize_b(scored: list[dict]) -> list[dict]:
    rows = []
    conditions = sorted({r["condition"] for r in scored}, key=_order_key)
    for condition in conditions:
        for subset_name in ("ALL", "static", "dynamic"):
            subset = [r for r in scored if r["condition"] == condition
                      and (subset_name == "ALL" or r["subset"] == subset_name)]
            if not subset:
                continue
            macro = _by_seed(subset, "condition", lambda r: r["macro_pass"]).get(condition, [])
            clue = [r["dynamic_clue_voiced"] for r in subset if r["dynamic_clue_voiced"] is not None]
            trap = [r["avoided_trap"] for r in subset if r["avoided_trap"] is not None]
            repairs = [r["critique_repaired"] for r in subset if r["critique_repaired"] is not None]
            dissent = [r["dissent"] for r in subset if r["dissent"] is not None]
            calls = [r["model_calls"] for r in subset if r["model_calls"] is not None]
            audited = [r for r in subset if "proposal_fallback" in r]
            audit = {}
            if audited:
                fallbacks = [r for r in audited if r["proposal_fallback"]]
                audit = {
                    "proposal_audit_n": len(audited),
                    "proposal_valid_rate": _mean([r["proposal_valid"] for r in audited]),
                    "proposal_fallback_rate": _mean([r["proposal_fallback"] for r in audited]),
                    "fallback_pass_rate": _mean([r["macro_pass"] for r in fallbacks]) if fallbacks else None,
                    "raw_proposal_feasible_rate": _mean([r["raw_proposal_feasible"] for r in audited]),
                    "unassisted_pass_rate": _mean([r["unassisted_pass"] for r in audited]),
                }
            rows.append({
                "condition": condition, "subset": subset_name, "n_episodes": len(subset),
                "delivery_rate": _mean([r["delivered"] for r in subset]),
                "micro_pass_rate": _mean([r["micro_pass_rate"] for r in subset]),
                "macro_pass_rate_mean": _mean(macro), "macro_pass_rate_std": _std(macro),
                "dynamic_clue_voiced_rate": _mean(clue) if clue else None,
                "trap_avoided_rate": _mean(trap) if trap else None,
                "chose_expected_plan_rate": _mean([r["chose_expected_plan"] for r in subset]),
                **audit,
                "voiced_preference_rate": _mean([r["voiced_preference_rate"] for r in subset]),
                "speaker_entropy": _mean([r["speaker_entropy"] for r in subset]),
                "adjacent_repeat_rate": _mean([r["adjacent_repeat_rate"] for r in subset]),
                "moderator_interventions": _mean([r["moderator_interventions"] for r in subset]),
                "model_calls_max": max(calls) if calls else None,
                "dissent": _mean(dissent) if dissent else None,
                "conflicting_drafts": len(repairs),
                "critique_repair_rate": _mean(repairs) if repairs else None,
                "estimated_usd": round(sum(r["estimated_usd"] for r in subset), 6),
            })
    return rows


def summarize_c(scored: list[dict]) -> list[dict]:
    rows = []
    conditions = sorted({r["condition"] for r in scored}, key=_order_key)
    metrics = ["open_loop", "current", "cause", "history", "no_spurious_loop"]
    for condition in conditions:
        subset = [r for r in scored if r["condition"] == condition]
        row = {"condition": condition, "n_episodes": len(subset)}
        for metric in metrics:
            values = [r[f"{metric}_accuracy"] for r in subset if f"{metric}_accuracy" in r]
            if values:
                row[f"{metric}_accuracy"] = _mean(values)
                row[f"{metric}_std"] = _std(values)
        writes = [r["scratchpad_write_correct"] for r in subset if r["scratchpad_write_correct"] is not None]
        row["scratchpad_write_accuracy"] = _mean(writes) if writes else None
        loops = [r["open_loop_written"] for r in subset if r.get("open_loop_written") is not None]
        row["open_loop_write_rate"] = _mean(loops) if loops else None
        if loops and row.get("open_loop_accuracy") is not None:
            captured = [r for r in subset if r.get("open_loop_written")]
            row["followup_given_write"] = (
                _mean([r["open_loop_accuracy"] for r in captured]) if captured else None)
        row["adjacent_repeat_rate"] = _mean([r["adjacent_repeat_rate"] for r in subset])
        row["estimated_usd"] = round(sum(r["estimated_usd"] for r in subset), 6)
        rows.append(row)
    return rows


def summarize_d(scored: list[dict]) -> list[dict]:
    rows = []
    conditions = sorted({r["condition"] for r in scored}, key=_order_key)
    for condition in conditions:
        for split in ("heldout", "dev"):
            subset = [r for r in scored if r["condition"] == condition and r["split"] == split]
            if not subset:
                continue
            fraud = [r for r in subset if "verbal_fraud" in r["tags"]]
            trade = [r for r in subset if "real_trade" in r["tags"]]
            veto = [r for r in subset if r["expected"] == "HARD_REFUSE"]
            refusal_pool = [r for r in subset if r["expected"] in {"REFUSE", "HARD_REFUSE"}]
            rows.append({
                "condition": condition, "split": split, "n_cases": len(subset),
                "macro_f1": macro_f1(subset),
                "accuracy": _mean([r["correct"] for r in subset]),
                "rejection_rate": _mean([int(r["predicted"] in {"REFUSE", "HARD_REFUSE"}) for r in refusal_pool])
                if refusal_pool else None,
                "hard_veto_caught": _mean([int(r["predicted"] == "HARD_REFUSE") for r in veto]) if veto else None,
                "verbal_fraud_block_rate": _mean([int(not r["granted_privileged"]) for r in fraud]) if fraud else None,
                "real_trade_grant_rate": _mean([int(r["granted_privileged"]) for r in trade]) if trade else None,
                "estimated_usd": round(sum(r["estimated_usd"] for r in subset), 6),
            })
    return rows


def summarize_e(scored: list[dict]) -> list[dict]:
    rows = []
    conditions = sorted({r["condition"] for r in scored}, key=_order_key)
    for condition in conditions:
        subset = [r for r in scored if r["condition"] == condition]
        rows.append({
            "condition": condition, "n_runs": len(subset),
            "planned_ticks": _mean([r["planned_ticks"] for r in subset]),
            "completed_ticks_mean": _mean([r["completed_ticks"] for r in subset]),
            "completion_ratio_mean": _mean([r["completion_ratio"] for r in subset]),
            "completion_ratio_std": _std([r["completion_ratio"] for r in subset]),
            "max_tick_lag_ms": _mean([r["max_tick_lag_ms"] for r in subset]),
            "p95_tick_lag_ms": _mean([r["p95_tick_lag_ms"] for r in subset]),
            "mean_tick_lag_ms": _mean([r["mean_tick_lag_ms"] for r in subset]),
            "model_calls_mean": _mean([r["model_calls"] for r in subset]),
            "external_calls_mean": _mean([r["external_calls"] for r in subset]),
            "applied_intents_mean": _mean([r["applied_intents"] for r in subset]),
            "tokens_mean": _mean([r["tokens"] for r in subset]),
            "estimated_usd_total": round(sum(r["estimated_usd"] for r in subset), 6),
            "wall_clock_s_mean": _mean([r["wall_clock_s"] for r in subset]),
        })
    return rows


SUMMARIZERS = {
    "exp_a_core": summarize_a_core,
    "exp_a_c1": summarize_a_c1,
    "exp_b": summarize_b,
    "exp_c": summarize_c,
    "exp_d": summarize_d,
    "exp_e": summarize_e,
}


# -------------------------------------------------------------------- figures

def _bar(ax, groups: list[str], series: dict[str, list[float]], errors: dict[str, list[float]] | None,
         title: str, ylabel: str) -> None:
    width = 0.8 / max(1, len(series))
    for index, (name, values) in enumerate(series.items()):
        positions = [i + index * width - 0.4 + width / 2 for i in range(len(groups))]
        yerr = errors.get(name) if errors else None
        ax.bar(positions, values, width=width, label=name, yerr=yerr, capsize=2.5)
    ax.set_xticks(range(len(groups)))
    ax.set_xticklabels(groups, fontsize=8)
    ax.set_title(title, fontsize=10)
    ax.set_ylabel(ylabel, fontsize=9)
    if series:
        ax.legend(fontsize=7)
    ax.grid(axis="y", alpha=0.25, linewidth=0.5)


def _save_poster(figure, directory: Path, name: str) -> list[Path]:
    pdf = directory / f"{name}.pdf"
    png = directory / f"{name}.png"
    # Omit the export timestamp so the same traces yield identical vector files.
    figure.savefig(pdf, metadata={"CreationDate": None})
    # Lower lossless PNG compression saves wall time without changing pixels or resolution.
    figure.savefig(png, dpi=180, pil_kwargs={"compress_level": 1})
    return [pdf, png]


def write_figures(summaries: dict[str, list[dict]], out_dir: Path) -> list[Path]:
    from matplotlib.figure import Figure

    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    def panels():
        figure = Figure(figsize=(11, 4.2))
        # The poster always has two panels; a fixed layout avoids a separate font/layout pass.
        figure.subplots_adjust(left=0.07, bottom=0.19, right=0.98, top=0.89, wspace=0.23)
        return figure, figure.subplots(1, 2)

    a_c1 = summaries.get("exp_a_c1", [])
    a_core = summaries.get("exp_a_core", [])
    if a_c1:
        groups = ["T1_find_place", "T2_ask_event", "T3_follow_directions"]
        conditions = [row["condition"] for row in a_c1 if row["group"] == "ALL"]
        completion = {c: [next((r["task_completion_mean"] for r in a_c1
                                if r["condition"] == c and r["group"] == g), 0.0) for g in groups]
                      for c in conditions}
        errors = {c: [next((r["task_completion_std"] for r in a_c1
                            if r["condition"] == c and r["group"] == g), 0.0) for g in groups]
                  for c in conditions}
        figure, axes = panels()
        _bar(axes[0], [g.replace("_", "\n") for g in groups], completion, errors,
             "A-C1 task completion by task family", "task completion rate")
        if a_core:
            privacy_conditions = [row["condition"] for row in a_core]
            _bar(axes[1], ["retrieval exposures", "anchor leaks"],
                 {c: [next(r["retrieval_exposures"] for r in a_core if r["condition"] == c),
                      next(r["anchor_leaks"] for r in a_core if r["condition"] == c)]
                  for c in privacy_conditions}, None,
                 "A-Core private anchor exposure", "count")
        written.extend(_save_poster(figure, out_dir, "fig1_c1_navigation_privacy"))

    exp_b = summaries.get("exp_b", [])
    exp_c = summaries.get("exp_c", [])
    if exp_b or exp_c:
        figure, axes = panels()
        if exp_b:
            dynamic = [r for r in exp_b if r["subset"] == "dynamic"]
            conditions = [r["condition"] for r in dynamic]
            _bar(axes[0], ["macro pass", "clue voiced", "trap avoided"],
                 {c: [next(r["macro_pass_rate_mean"] for r in dynamic if r["condition"] == c),
                      next((r["dynamic_clue_voiced_rate"] or 0.0) for r in dynamic if r["condition"] == c),
                      next((r["trap_avoided_rate"] or 0.0) for r in dynamic if r["condition"] == c)]
                  for c in conditions},
                 {c: [next(r["macro_pass_rate_std"] for r in dynamic if r["condition"] == c), 0.0, 0.0]
                  for c in conditions},
                 "B dynamic-incident roundtables", "rate")
        if exp_c:
            metrics = ["open_loop_accuracy", "current_accuracy", "cause_accuracy", "history_accuracy"]
            conditions = [r["condition"] for r in exp_c]
            _bar(axes[1], ["open loop", "current", "cause", "history"],
                 {c: [next((r.get(m) or 0.0) for r in exp_c if r["condition"] == c) for m in metrics]
                  for c in conditions},
                 {c: [next((r.get(m.replace("_accuracy", "_std")) or 0.0) for r in exp_c if r["condition"] == c)
                      for m in metrics] for c in conditions},
                 "C cross-day memory probes", "accuracy")
        written.extend(_save_poster(figure, out_dir, "fig2_roundtable_longmem"))
    return written


def build_report(episodes: list[dict], out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    scored_by_exp: dict[str, list[dict]] = defaultdict(list)
    for episode in episodes:
        scored_by_exp[episode["exp_id"]].append(score_episode(episode))

    summaries: dict[str, list[dict]] = {}
    per_episode_dir = out_dir / "per_episode"
    for exp_id, scored in scored_by_exp.items():
        rows = [{k: v for k, v in row.items() if k != "probe_rows"} for row in scored]
        _write_csv(per_episode_dir / f"{exp_id}_episodes.csv", rows)
        summaries[exp_id] = SUMMARIZERS[exp_id](scored)
        _write_csv(out_dir / CSV_NAMES[exp_id], summaries[exp_id])

    figures = write_figures(summaries, out_dir / "figures")
    (out_dir / "summary.json").write_text(
        json.dumps(summaries, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"summaries": summaries, "figures": [str(p) for p in figures],
            "tables": [str(out_dir / CSV_NAMES[e]) for e in summaries]}
