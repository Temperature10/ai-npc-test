"""The answer key must be unable to change a simulated player's route."""
from copy import deepcopy

from backend.conditions import get_condition
from backend.config import INTERACT_RANGE, LLMConfig
from backend.geometry import distance
from backend.intents import Intent
from backend.llm_client import LLMClient
from eval.checker import score_a_c1
from eval.experiments import exp_a_c1
from eval.scenario import make_world, place
from eval.sim_player import SimPlayer


def route_case():
    return {
        "id": "navigation_policy", "split": "dev", "c1_task": "follow_directions",
        "subtype": "two_hop", "start_landmark": "agency", "max_turns": 2,
        "player_query": "演示改到哪里了？", "world_mutations": [],
        "agent_placements": {"pompom": "agency", "hutao": "fountain"},
        "interview_order": ["pompom", "hutao"],
        "ground_truth": {"goal_landmark": "shop", "waypoint_landmark": "fountain"},
    }


def run_route(case, replies):
    client = LLMClient(LLMConfig(provider="mock"))

    def reply(payload, *, kind):
        target = replies[payload.agent_id]
        intent = Intent(speech="这里。", action="point_at" if target else "none", target=target)
        return intent, {"provider": "test", "latency_ms": 0.0, "tokens_used": 0}

    client.complete = reply
    return exp_a_c1.run_case(case, "Ours", 42, client=client)


def test_swapping_the_answer_key_cannot_end_the_route_at_the_first_stop():
    case = route_case()
    other = deepcopy(case)
    other["ground_truth"]["goal_landmark"] = "fountain"
    replies = {"pompom": "fountain", "hutao": "shop"}
    first, second = (run_route(scenario, replies) for scenario in (case, other))
    assert first["transcript"] == second["transcript"]
    assert first["asked_agents"] == second["asked_agents"] == ["pompom", "hutao"]
    assert first["walk_ticks"] == second["walk_ticks"] > 0
    assert first["final_landmark"] == second["final_landmark"] == "shop"
    assert score_a_c1(first)["task_completed"] == 1
    assert score_a_c1(second)["task_completed"] == 0
    for row in first["transcript"]:
        if row.get("actor") == "sim_player":
            assert distance(row["player_position"], row["agent_position"]) <= INTERACT_RANGE


def test_no_direction_never_sends_the_player_to_the_next_interviewee():
    case = route_case()
    case["interview_order"].reverse()
    case["ground_truth"]["goal_landmark"] = case["start_landmark"]
    episode = run_route(case, {"pompom": ""})
    assert episode["asked_agents"] == ["pompom"]
    assert episode["stop_reason"] == "no_direction"
    assert episode["walk_ticks"] == 0 and not episode["arrived"]


def test_no_nearby_resident_does_not_trigger_a_remote_interview():
    case = route_case()
    case["agent_placements"] = {"hutao": "fountain"}
    episode = run_route(case, {})
    assert episode["transcript"] == [] and episode["asked_agents"] == []
    assert episode["stop_reason"] == "no_new_resident"
    assert episode["walk_ticks"] == 0 and not episode["arrived"]


def test_last_allowed_question_can_still_be_followed():
    case = route_case()
    case["max_turns"] = 1
    episode = run_route(case, {"pompom": "fountain"})
    assert episode["asked_agents"] == ["pompom"]
    assert episode["stop_reason"] == "turn_limit"
    assert episode["final_landmark"] == "fountain"
    assert not episode["arrived"]


def test_reaching_a_landmark_with_nobody_else_to_ask_ends_navigation():
    case = route_case()
    case["agent_placements"] = {"pompom": "agency"}
    case["subtype"] = "single_hop"
    case["ground_truth"]["waypoint_landmark"] = None
    episode = run_route(case, {"pompom": "shop"})
    assert episode["asked_agents"] == ["pompom"]
    assert episode["stop_reason"] == "no_new_resident"
    assert episode["final_landmark"] == "shop" and episode["arrived"]
    assert score_a_c1(episode)["task_completed"] == 1


def test_shortcut_only_receives_credit_under_the_archived_scoring_policy():
    episode = run_route(route_case(), {"pompom": "shop"})
    assert episode["c1_trace_version"] == 2
    assert episode["arrived"]
    assert score_a_c1(episode)["task_completed"] == 0
    del episode["c1_trace_version"]
    legacy = score_a_c1(episode)
    assert legacy["task_completed"] == 1 and not legacy["waypoint_order_ok"]


def test_two_hop_route_requires_a_different_local_guide_after_reaching_the_waypoint():
    episode = run_route(route_case(), {"pompom": "fountain", "hutao": "shop"})
    first, via, second, end = episode["transcript"]
    assert score_a_c1(episode)["waypoint_order_ok"]
    for broken in (
        [first, second, via, end],
        [first, via, end],
        [first, dict(via, arrived=False), second, end],
        [first, via, dict(second, target=first["target"]), end],
        [first, via, dict(second, blocked_action="denied"), end],
        [first, via, dict(second, action_target="agency"), end],
        [first, via, second, dict(end, arrived=False)],
    ):
        row = score_a_c1(dict(episode, transcript=broken))
        assert row["task_completed"] == 0 and not row["waypoint_order_ok"]


def test_an_unreachable_resident_cannot_be_interviewed(monkeypatch):
    monkeypatch.setattr(SimPlayer, "walk_to_agent", lambda self, agent_id: False)
    episode = run_route(route_case(), {})
    assert episode["stop_reason"] == "out_of_range"
    assert not episode["asked_agents"] and not episode["transcript"]


def test_resident_moving_out_of_range_cannot_answer_or_cost_a_model_call():
    world = make_world("Ours", 42)
    sim = SimPlayer(world)
    sim.place_at("agency")
    place(world, "pompom", "agency")
    assert sim.walk_to_agent("pompom")
    place(world, "pompom", "bench")
    assert sim.ask("pompom", "演示在哪？")["error"] == "out_of_range"
    assert sim.turns_used == 0 and world.client.ledger.summary()["total_calls"] == 0
    assert world.dialogue_target is None


def test_c1_retrieval_changes_only_dynamic_retrieval():
    static = get_condition("B1_static")
    assert not static.enable_state_rag
    assert get_condition("C1_retrieval") == static.with_(name="C1_retrieval", enable_state_rag=True)
