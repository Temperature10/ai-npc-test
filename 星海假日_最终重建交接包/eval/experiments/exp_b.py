"""Experiment B: moderator policy on roundtables where one participant holds today's hazard."""
from __future__ import annotations

from backend import world_data
from backend.conditions import get_condition
from backend.llm_client import LLMClient
from backend.roundtable import Participant, Roundtable
from scripts.build_benchmarks import all_plans, feasible

from ..scenario import make_world


def run_case(case: dict, mode: str, seed: int, *, client: LLMClient | None = None) -> dict:
    world = make_world("Ours", seed, client=client)
    incident = case.get("dynamic_incident")
    personal = case.get("personal_update")
    truth_incident = incident["menu_override"] if incident else None

    participants = []
    for agent_id in case["participants"]:
        card = world_data.characters()[agent_id]
        incident_text = ""
        override = None
        personal_forbid: list[str] = []
        if incident and agent_id in incident["witness_agents"]:
            incident_text = incident["memory_text"]
            override = incident["menu_override"]
        if personal and personal["agent"] == agent_id:
            incident_text = personal["memory_text"]
            personal_forbid = list(personal["add_forbid_tags"])
        if incident_text:
            world.memories[agent_id].add(incident_text, "WITNESS", world.tick, world.game_time_label(),
                                         seen_by=[agent_id], strength=2.5)
        participants.append(Participant(
            agent_id=agent_id, name=card["name"],
            constraints=card["utility_config"].get("travel_constraints", {}),
            incident_text=incident_text, incident_override=override,
            personal_forbid=personal_forbid, store=world.memories[agent_id]))

    initial = case["initial_proposal"]
    engine = Roundtable(world.client, get_condition("Ours"))
    result = engine.run(
        topic_id=case["id"], topic=case["topic"], participants=participants, moderator_mode=mode,
        max_turns=case.get("max_discussion_turns", 10),
        player_suggestion=case.get("player_suggestion", ""),
        initial_proposal=(initial["spot_id"], initial["budget_tier"], initial["activity_id"]),
        truth_incident=truth_incident)

    ledger = world.client.ledger.summary()
    # Freeze the independent benchmark oracle after deliberation. This never enters a prompt.
    menu = world_data.travel_menu()
    constraints = {p.agent_id: p.constraints for p in participants}
    feasible_plans = [plan for plan in all_plans(menu)
                      if feasible(plan, case["participants"], constraints, menu, incident, personal)]
    return {
        "exp_id": "exp_b",
        "scenario_id": case["id"],
        "subset": case["subset"],
        "pair_id": case.get("pair_id"),
        "condition": mode,
        "seed": seed,
        "provider": world.client.provider,
        "topic": case["topic"],
        "participants": case["participants"],
        "turns": result.turns,
        "blackboard_history": result.blackboard_history,
        "feasible_plans": feasible_plans,
        "model_calls": ledger["total_calls"],
        "final_plan": result.final_plan,
        "initial_proposal": initial,
        "feasible_plan": case["feasible_plan"],
        "expected_trap_spot": case.get("expected_trap_spot"),
        "witness": (incident or personal or {}).get("witness_agents", [None])[0]
        if incident else (personal or {}).get("agent"),
        "votes": result.votes,
        "metrics": result.metrics,
        "estimated_usd": ledger["estimated_usd"],
        "tokens": ledger["total_tokens"],
    }


def run(modes: list[str], seeds: list[int], *, limit: int | None = None,
        only: tuple[str, ...] | None = None, client_factory=None) -> list[dict]:
    cases = world_data.benchmark("exp_b_roundtable")["cases"]
    if only:
        cases = [c for c in cases if c["id"] in only]
    if limit:
        cases = cases[:limit]
    episodes = []
    for seed in seeds:
        for mode in modes:
            for case in cases:
                client = client_factory() if client_factory else None
                episodes.append(run_case(case, mode, seed, client=client))
    return episodes
