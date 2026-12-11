"""Experiment E: what the System-1 / System-2 split costs and saves at run time.

Both conditions run the same world and the same event table. `Pure-LLM Tick` asks all six
residents for a move every tick and *applies* the returned intents through the normal sandbox,
so the comparison is about two architectures doing the same job, not about one of them idling.
"""
from __future__ import annotations

import time

from backend import world_data
from backend.budget import BudgetExceeded
from backend.llm_client import LLMClient
from backend.prompts import PromptPayload

from ..scenario import make_world


def _tick_payload(world, agent_id: str) -> PromptPayload:
    card = world_data.characters()[agent_id]
    agent = world.agents[agent_id]
    here = world.map.landmark_at(agent.x, agent.z, radius=6.0) or world.map.nearest_landmark(agent.x, agent.z)
    return PromptPayload(
        agent_id=agent_id, agent_name=card["name"],
        persona_style=card["persona_core"]["speaking_style"],
        style_exemplars=card["persona_core"]["style_exemplars"][:3],
        world_tag=card["world_tag"],
        game_time=world.game_time_label(),
        location_label=world.map.landmark_label(here),
        player_message="这一帧你要去哪里？用 move_to 指定一个地标，或用 none 原地停留。",
        allowed_actions=["none", "move_to"],
        legal_landmarks=[{"id": lm.id, "name": lm.name} for lm in world.map.landmarks.values()],
        kind="tick_decision",
    )


def run_case(case: dict, condition: str, seed: int, *, client: LLMClient | None = None,
             planned_ticks: int | None = None, duration_seconds: float | None = None) -> dict:
    world = make_world("Ours", seed, client=client, enable_encounters=(condition == "Ours Hybrid"))
    planned = planned_ticks or case["planned_ticks"]
    deadline = time.perf_counter() + duration_seconds if duration_seconds else None
    events = {event["tick"]: event for event in case["events"]}
    model_agents = case["model_agents"]

    lags: list[float] = []
    applied = 0
    completed = 0
    events_hit = 0
    started = time.perf_counter()
    budget_stop = False
    for tick in range(planned):
        if deadline and time.perf_counter() >= deadline:
            break
        tick_start = time.perf_counter()
        if tick in events:
            event = events[tick]
            if event["type"] == "player_visit":
                x, z = world.map.approach_world(event["landmark"])
                world.teleport_player(x, z)
            events_hit += 1
        world.step()
        if condition == "Pure-LLM Tick":
            for agent_id in model_agents:
                try:
                    intent, _ = world.client.complete(_tick_payload(world, agent_id), kind="tick_decision")
                except BudgetExceeded:
                    budget_stop = True
                    break
                if intent.action == "move_to" and intent.target in world.map.landmarks:
                    agent = world.agents[agent_id]
                    agent.target_landmark = intent.target
                    world._set_path(agent, world.map.approach_world(intent.target))
                    applied += 1
            if budget_stop:
                break
        completed = tick + 1
        lags.append((time.perf_counter() - tick_start) * 1000)

    ledger = world.client.ledger.summary()
    return {
        "exp_id": "exp_e",
        "scenario_id": case["id"],
        "condition": condition,
        "seed": seed,
        "provider": world.client.provider,
        "planned_ticks": planned,
        "completed_ticks": completed,
        "tick_lag_ms": [round(v, 4) for v in lags],
        "applied_intents": applied,
        "events_hit": events_hit,
        "events_missed": max(0, len([t for t in events if t < planned]) - events_hit),
        "encounters": len(world.encounter_log),
        "external_calls": ledger["external_calls"],
        "model_calls": ledger["total_calls"],
        "tokens": ledger["total_tokens"],
        "estimated_usd": ledger["estimated_usd"],
        "wall_clock_s": round(time.perf_counter() - started, 3),
        "budget_stop": budget_stop,
    }


def run(conditions: list[str], seeds: list[int], *, planned_ticks: int | None = None,
        duration_seconds: float | None = None, client_factory=None,
        on_episode=None) -> list[dict]:
    case = world_data.benchmark("exp_e_efficiency")["cases"][0]
    episodes = []
    for seed in seeds:
        for condition in conditions:
            client = client_factory() if client_factory else None
            episode = run_case(case, condition, seed, client=client,
                               planned_ticks=planned_ticks, duration_seconds=duration_seconds)
            episodes.append(episode)
            if on_episode:
                on_episode(episode)
    return episodes
