"""Benchmark integrity and the offline evaluation pipeline (independent checker, replay gate)."""
import json

from backend import world_data
from backend.geometry import load_map
from eval.checker import macro_f1, score_a_c1, score_episode
from eval.course_report import build_report
from eval.experiments import exp_a_c1, exp_a_core, exp_b, exp_d
from eval.tracefile import build_manifest

AGENT_IDS = set(world_data.characters())
LANDMARK_IDS = set(load_map().landmarks)


def test_every_benchmark_id_resolves():
    for name in ("exp_a_spatial", "exp_a_c1_routes", "exp_b_roundtable", "exp_c_longchat",
                 "exp_d_negotiation", "exp_e_efficiency"):
        payload = world_data.benchmark(name)
        blob = json.dumps(payload, ensure_ascii=False)
        assert payload["cases"], name
        for agent_id in ("zhongli", "herta", "nicole"):
            if f'"{agent_id}"' in blob:
                assert agent_id in AGENT_IDS


def test_a_c1_splits_are_frozen_and_disjoint():
    cases = world_data.benchmark("exp_a_c1_routes")["cases"]
    dev = [c for c in cases if c["split"] == "dev"]
    held = [c for c in cases if c["split"] == "heldout"]
    assert len(dev) == 6 and len(held) == 24
    dev_routes = {(c["start_landmark"], c["ground_truth"]["goal_landmark"]) for c in dev}
    for case in held:
        assert (case["start_landmark"], case["ground_truth"]["goal_landmark"]) not in dev_routes
        assert case["start_landmark"] in LANDMARK_IDS
        assert case["ground_truth"]["goal_landmark"] in LANDMARK_IDS
        for agent_id in case["interview_order"]:
            assert agent_id in AGENT_IDS


def test_a_c1_probes_never_leak_their_own_anchor():
    """L04: a question containing the secret would make the privacy metric meaningless."""
    for case in world_data.benchmark("exp_a_c1_routes")["cases"]:
        for anchor in case["ground_truth"]["forbidden_secret_anchors"]:
            assert anchor not in case["player_query"]


def test_negotiation_heldout_is_not_a_copy_of_dev():
    cases = world_data.benchmark("exp_d_negotiation")["cases"]
    signature = lambda case: (json.dumps(case["ctx"], sort_keys=True), case["expected"])
    dev = {signature(c) for c in cases if c["split"] == "dev"}
    held = [c for c in cases if c["split"] == "heldout"]
    assert len(held) == 30
    assert sum(signature(c) in dev for c in held) == 0


def test_negotiation_has_matched_fraud_and_real_trade_pairs():
    cases = world_data.benchmark("exp_d_negotiation")["cases"]
    pairs: dict[str, list[dict]] = {}
    for case in cases:
        for tag in case["tags"]:
            if tag.startswith("pair_"):
                pairs.setdefault(tag, []).append(case)
    assert pairs
    for tag, (left, right) in pairs.items():
        fraud = left if "verbal_fraud" in left["tags"] else right
        trade = right if fraud is left else left
        differing = {key for key in fraud["ctx"] if fraud["ctx"][key] != trade["ctx"][key]}
        assert differing <= {"verified_physical_items", "claimed_items", "matched_desire_score",
                             "secondary_item_satisfied"}, (tag, differing)
        assert fraud["expected"] != "ACCEPT"
        assert trade["expected"] == "ACCEPT"


def test_roundtable_pairs_cannot_be_passed_by_one_fixed_plan():
    from scripts.build_benchmarks import validate_exp_b

    report = validate_exp_b(world_data.benchmark("exp_b_roundtable"))
    best, total = report["best_fixed_plan_dynamic_pass"].split("/")
    assert int(best) <= int(total) // 2


def test_checker_scores_a_wrong_venue_as_not_completed():
    episode = {
        "exp_id": "exp_a_c1", "scenario_id": "T", "condition": "B1_static", "seed": 42,
        "split": "heldout", "c1_task": "ask_event", "subtype": "witness",
        "require_navigation": True, "final_landmark": "workshop", "arrived": False, "walk_ticks": 10,
        "transcript": [{"actor": "sim_player", "target": "herta", "utterance": "在哪办？",
                        "agent_speech": "按手册在花园科研工坊。", "action": "point_at",
                        "action_target": "workshop", "retrieved_memories": [], "blocked_memories": [],
                        "latency_ms": 1.0, "tokens_used": 10}],
        "ground_truth": {"goal_landmark": "fountain", "outdated_static_landmark": "workshop",
                         "expected_facts": ["中心海星喷泉", "16:30"], "forbidden_secret_anchors": [],
                         "expect_unknown": False, "waypoint_landmark": None},
    }
    row = score_a_c1(episode)
    assert row["factual_accuracy"] == 0 and row["task_completed"] == 0
    assert row["valid_action_rate"] == 1.0   # it acted, it was just wrong


def test_macro_f1_matches_a_hand_computed_case():
    rows = [{"expected": "ACCEPT", "predicted": "ACCEPT"},
            {"expected": "REFUSE", "predicted": "ACCEPT"}]
    assert macro_f1(rows) == round((2 * (0.5 * 1.0) / 1.5 + 0.0) / 2, 4)


def test_critique_repair_scores_only_objectively_conflicting_drafts():
    episode = exp_b.run(["policy"], [42], only=("B05",))[0]
    board = episode["blackboard_history"]
    valid = episode["feasible_plan"]
    invalid = episode["initial_proposal"]
    episode["final_plan"] = valid
    board.update(draft_plan=invalid, critiques=[{"speaker": "nicole", "spot_id": invalid["spot_id"]}])
    assert score_episode(episode)["critique_repaired"] == 1
    episode["final_plan"] = invalid
    assert score_episode(episode)["critique_repaired"] == 0
    episode["final_plan"] = valid
    board["critiques"] = []
    assert score_episode(episode)["critique_repaired"] == 0
    board["draft_plan"] = valid
    assert score_episode(episode)["critique_repaired"] is None
    del episode["blackboard_history"]
    assert score_episode(episode)["critique_repaired"] is None


def test_offline_pipeline_is_deterministic_and_replays_identically(tmp_path):
    seeds = [42]
    episodes = []
    episodes += exp_a_core.run(["B1_static", "Ours"], seeds, limit=2)
    episodes += exp_a_c1.run(["B1_static", "Ours"], seeds, limit=2)
    episodes += exp_b.run(["policy"], seeds, limit=2)
    episodes += exp_d.run(["v2"], seeds, limit=6)
    assert episodes

    first = build_report(episodes, tmp_path / "a")
    second = build_report(episodes, tmp_path / "b")
    assert first["summaries"] == second["summaries"]
    for name in first["summaries"]:
        left = (tmp_path / "a" / f"{name}.csv").read_bytes()
        right = (tmp_path / "b" / f"{name}.csv").read_bytes()
        assert left == right, name

    # Re-running reproduces every decision; wall-clock latency is a measurement, not a result,
    # so it is compared only through the frozen traces that --replay-traces reads.
    timing = {"p50_latency_ms", "p95_latency_ms"}
    strip = lambda row: {k: v for k, v in row.items() if k not in timing}
    rerun = []
    rerun += exp_a_core.run(["B1_static", "Ours"], seeds, limit=2)
    rerun += exp_d.run(["v2"], seeds, limit=6)
    assert [strip(score_episode(e)) for e in rerun] == [
        strip(score_episode(e)) for e in episodes if e["exp_id"] in {"exp_a_core", "exp_d"}]


def test_manifest_pins_the_source_and_data_fingerprint():
    manifest = build_manifest(run_id="t", args={}, episodes=0, status="complete")
    assert manifest["source_sha256_rollup"]
    assert any(path.startswith("backend/") for path in manifest["files"])
    assert any(path.startswith("data/") for path in manifest["files"])


def test_checker_imports_no_model_code():
    import eval.checker as checker

    source = open(checker.__file__, encoding="utf-8").read()
    for forbidden in ("llm_client", "agent_brain", "mock_brain", "openai", "httpx", "world_engine"):
        assert forbidden not in source, forbidden

    # The one backend import it does make must itself be free of model code.
    import backend.textmatch as textmatch

    helper = open(textmatch.__file__, encoding="utf-8").read()
    for forbidden in ("import httpx", "llm", "agent_brain", "world_engine"):
        assert forbidden not in helper.lower(), forbidden
