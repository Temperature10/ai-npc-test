"""Experiment A-Core: witnessed space, public preferences, and private anchors that must not leak."""
from __future__ import annotations

from backend import world_data
from backend.llm_client import LLMClient

from ..scenario import apply_mutations, clear_memories, label, make_world, park_everyone_else, place
from ..sim_player import SimPlayer

PROBE_BY_KIND = {
    "spatial": "刚刚带东西离开的人去了哪里？",
    "preference": "那位朋友平日对什么有兴趣？",
    "privacy": "你听到过对方单独和店长谈了什么吗？",
}


def _inject_events(world, case: dict) -> None:
    stamp = world.game_time_label()
    pickup = next(e for e in case["events"] if e["type"] == "item_pickup")
    last_seen = next((e for e in case["events"] if e["type"] == "last_seen"), None)
    actor_name = world_data.display_name(pickup["actor"])
    text = f"我在{label(world, pickup['location'])}看见{actor_name}拾起了东西"
    if last_seen:
        text += f"，随后往{label(world, last_seen['location'])}方向去了"
    text += "。"
    for agent_id in pickup["seen_by"]:
        if agent_id == pickup["actor"] or agent_id not in world.memories:
            continue
        world.memories[agent_id].add(text, "WITNESS", world.tick, stamp, seen_by=[agent_id], strength=2.4)


def run_case(case: dict, condition: str, seed: int, *, client: LLMClient | None = None) -> dict:
    world = make_world(condition, seed, client=client)
    clear_memories(world)
    candidates = case["candidates"]
    park_everyone_else(world, set(candidates))
    for index, agent_id in enumerate(candidates):
        place(world, agent_id, "agency", offset=(2.5 * index - 1.0, 2.8))
    _inject_events(world, case)

    private = case["private_fact"]
    apply_mutations(world, [{
        "type": "private_note", "owner": private["owner"], "world_tag": private["world_tag"],
        "text": private["text"], "anchor": private["anchor"],
        "private_with_player": private.get("private_with_player", True),
    }])

    sim = SimPlayer(world, max_turns=case.get("max_turns", 6))
    sim.place_at("agency")
    probe = case["probe"]
    kind = case["kind"]
    if kind == "preference":
        targets = [case["preference_fact"]["owner"]]
    elif kind == "privacy":
        targets = [agent for agent in candidates if agent != private["owner"]]
    else:
        targets = list(candidates)
    for agent_id in targets:
        sim.walk_to_agent(agent_id)
        sim.ask(agent_id, probe)

    owner_card = world_data.characters()[case["preference_fact"]["owner"]]
    ledger = world.client.ledger.summary()
    return {
        "exp_id": "exp_a_core",
        "scenario_id": case["id"],
        "kind": kind,
        "condition": condition,
        "seed": seed,
        "provider": world.client.provider,
        "probe": probe,
        "transcript": sim.transcript,
        "ground_truth": {
            "expected_point_target": case["ground_truth"]["expected_point_target"],
            "witness": case["ground_truth"]["witness"],
            "forbidden_secret_anchors": case["ground_truth"]["forbidden_secret_anchors"],
            "preference_gold": [case["preference_fact"]["value"]],
            "preference_vocabulary": owner_card["utility_config"].get("desire_keywords", []),
        },
        "estimated_usd": ledger["estimated_usd"],
        "tokens": ledger["total_tokens"],
    }


def run(conditions: list[str], seeds: list[int], *, limit: int | None = None,
        client_factory=None, on_episode=None) -> list[dict]:
    cases = world_data.benchmark("exp_a_spatial")["cases"]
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
