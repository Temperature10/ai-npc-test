"""Experiment A-C1: held-out routes, relocated events and follow-the-directions navigation.

The SimPlayer walks wherever the NPC points, so a baseline that confidently names a stale venue
really does arrive at the wrong place and the episode is recorded as not completed.
"""
from __future__ import annotations

from backend import world_data
from backend.llm_client import LLMClient

from ..scenario import apply_mutations, clear_memories, make_world, park_everyone_else, place
from ..sim_player import SimPlayer, distance_to_landmark

FOLLOWUP_QUESTION = "那我该去哪儿？"


def run_case(case: dict, condition: str, seed: int, *, client: LLMClient | None = None) -> dict:
    world = make_world(condition, seed, client=client)
    clear_memories(world)
    placements = case.get("agent_placements") or {}
    involved = set(placements) | set(case["interview_order"])
    park_everyone_else(world, involved)
    for agent_id, landmark_id in placements.items():
        place(world, agent_id, landmark_id)
    apply_mutations(world, case["world_mutations"])

    sim = SimPlayer(world, max_turns=case.get("max_turns", 4))
    sim.place_at(case["start_landmark"])

    asked: list[str] = []
    pending = list(case["interview_order"])
    current = pending.pop(0) if pending else None
    last_pointer: str | None = None

    while current and sim.turns_used < sim.max_turns:
        sim.walk_to_agent(current)
        question = case["player_query"] if not asked else case["player_query"]
        entry = sim.ask(current, question)
        asked.append(current)
        if entry["action"] == "point_at" and entry["action_target"]:
            last_pointer = entry["action_target"]
            walk = sim.follow_pointer(last_pointer)
            if walk.get("type") == "walk" and walk.get("arrived"):
                here = walk["target"]
                nearby = [a for a in sim.agents_near(6.0) if a not in asked]
                if here == case["ground_truth"].get("goal_landmark"):
                    break
                if nearby:
                    current = nearby[0]
                    continue
            break
        if pending:
            current = pending.pop(0)
            continue
        break

    goal = case["ground_truth"].get("goal_landmark")
    arrived = bool(goal) and distance_to_landmark(world, goal) <= 2.5
    final_landmark = world.map.landmark_at(world.player.x, world.player.z, radius=4.0)
    ledger = world.client.ledger.summary()
    return {
        "exp_id": "exp_a_c1",
        "scenario_id": case["id"],
        "split": case["split"],
        "c1_task": case["c1_task"],
        "subtype": case["subtype"],
        "condition": condition,
        "seed": seed,
        "provider": world.client.provider,
        "player_query": case["player_query"],
        "require_navigation": case.get("require_navigation", True),
        "transcript": sim.transcript,
        "asked_agents": asked,
        "final_landmark": final_landmark,
        "final_position": [round(world.player.x, 2), round(world.player.z, 2)],
        "arrived": arrived,
        "walk_ticks": sim.walk_ticks,
        "ground_truth": case["ground_truth"],
        "estimated_usd": ledger["estimated_usd"],
        "tokens": ledger["total_tokens"],
    }


def run(conditions: list[str], seeds: list[int], *, splits: tuple[str, ...] = ("heldout",),
        limit: int | None = None, only: tuple[str, ...] | None = None,
        client_factory=None, on_episode=None) -> list[dict]:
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
                episode = run_case(case, condition, seed, client=client)
                episodes.append(episode)
                if on_episode:
                    on_episode(episode)
    return episodes
