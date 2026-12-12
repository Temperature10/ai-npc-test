"""Experiment A-C1: held-out routes, relocated events and follow-the-directions navigation.

The SimPlayer walks wherever the NPC points, so a baseline that confidently names a stale venue
really does arrive at the wrong place and the episode is recorded as not completed.
"""
from __future__ import annotations

from backend import world_data
from backend.llm_client import LLMClient

from ..scenario import apply_mutations, clear_memories, make_world, park_everyone_else, place
from ..sim_player import ARRIVAL_RANGE, SimPlayer, distance_to_landmark


def _follow_directions(sim: SimPlayer, question: str, require_navigation: bool) -> tuple[list[str], str]:
    """Use the same public policy at every stop, including the starting landmark."""
    asked: list[str] = []
    while sim.turns_used < sim.max_turns:
        resident = next((actor for actor in sim.agents_near() if actor not in asked), None)
        if resident is None:
            return asked, "no_new_resident"
        if not sim.walk_to_agent(resident):
            return asked, "out_of_range"
        entry = sim.ask(resident, question)
        if entry.get("error"):
            return asked, entry["error"]
        asked.append(resident)
        entry["needs_action"] = require_navigation
        if not require_navigation:
            return asked, "question_only"
        if entry["action"] != "point_at" or not entry["action_target"] or entry["blocked_action"]:
            return asked, "no_direction"
        walk = sim.follow_pointer(entry["action_target"])
        if not walk["arrived"]:
            return asked, "unreachable"
    return asked, "turn_limit"


def run_case(case: dict, condition: str, seed: int, *, client: LLMClient | None = None) -> dict:
    world = make_world(condition, seed, client=client)
    clear_memories(world)
    placements = case.get("agent_placements") or {}
    park_everyone_else(world, set(placements))
    for agent_id, landmark_id in placements.items():
        place(world, agent_id, landmark_id)
    apply_mutations(world, case["world_mutations"])

    sim = SimPlayer(world, max_turns=case.get("max_turns", 4))
    sim.place_at(case["start_landmark"])

    require_navigation = case.get("require_navigation", True)
    asked, stop_reason = _follow_directions(sim, case["player_query"], require_navigation)

    # Scoring starts only after the route is closed. Merely spawning at the
    # answer or walking up to a resident does not count as following directions.
    truth = case["ground_truth"]
    goal = truth.get("goal_landmark")
    walks = [row for row in sim.transcript if row.get("type") in {"walk", "walk_agent"}]
    arrived = bool(goal and walks and walks[-1]["arrived"] and distance_to_landmark(world, goal) <= ARRIVAL_RANGE)
    final_landmark = world.map.landmark_at(world.player.x, world.player.z, radius=4.0)
    ledger = world.client.ledger.summary()
    return {
        "exp_id": "exp_a_c1",
        "c1_trace_version": 2,
        "scenario_id": case["id"],
        "split": case["split"],
        "c1_task": case["c1_task"],
        "subtype": case["subtype"],
        "condition": condition,
        "seed": seed,
        "provider": world.client.provider,
        "player_query": case["player_query"],
        "require_navigation": require_navigation,
        "stop_reason": stop_reason,
        "transcript": sim.transcript,
        "asked_agents": asked,
        "final_landmark": final_landmark,
        "final_position": [round(world.player.x, 2), round(world.player.z, 2)],
        "arrived": arrived,
        "walk_ticks": sim.walk_ticks,
        "ground_truth": truth,
        "estimated_usd": ledger["estimated_usd"],
        "tokens": ledger["total_tokens"],
    }


def run(conditions: list[str], seeds: list[int], *, splits: tuple[str, ...] = ("heldout",),
        limit: int | None = None, only: tuple[str, ...] | None = None,
        client_factory=None) -> list[dict]:
    cases = [c for c in world_data.benchmark("exp_a_c1_routes")["cases"] if c["split"] in splits]
    if only:
        cases = [c for c in cases if c["id"] in only]
    if limit:
        cases = cases[:limit]
    episodes = []
    for seed in seeds:
        for condition in conditions:
            for case in cases:
                client = client_factory() if client_factory else None
                episodes.append(run_case(case, condition, seed, client=client))
    return episodes
