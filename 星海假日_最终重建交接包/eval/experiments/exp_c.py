"""Experiment C: five in-game days, a mid-stream change of mind, and a promise to follow up.

Warm-up turns go through the real chat pipeline, so the scratchpad is written by the model's own
`scratchpad_patch` rather than pre-filled by the harness - that is the write path we want to test.
"""
from __future__ import annotations

import copy

from backend import world_data
from backend.llm_client import LLMClient
from backend.memory_store import tokenize

from ..scenario import clear_memories, make_world, park_everyone_else, place

CHANGE_TURN = 32
PROMISE_TURN = 44


def _similarity(a: str, b: str) -> float:
    ta, tb = set(tokenize(a)), set(tokenize(b))
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / ((len(ta) * len(tb)) ** 0.5)


def run_case(case: dict, condition: str, seed: int, *, client: LLMClient | None = None,
             warmup_limit: int | None = None) -> dict:
    agent_id = case["agent_id"]
    world = make_world(condition, seed, client=client)
    clear_memories(world)
    park_everyone_else(world, {agent_id})
    place(world, agent_id, "agency")
    world.teleport_player(*world.map.approach_world("agency"))

    store = world.memories[agent_id]
    warmup = case["warmup"]
    if warmup_limit:
        keep = {CHANGE_TURN, PROMISE_TURN}
        warmup = [turn for turn in warmup if turn["turn"] in keep or turn["turn"] <= warmup_limit]

    scratchpad_write_correct = None
    change_patch = None
    promise_patch = None
    day4_snapshot = None
    for entry in warmup:
        world.day = entry["day"]
        reply = world.chat(agent_id, entry["player"], enforce_range=False)
        world.end_chat(agent_id)
        inspector = reply.get("inspector_debug", {})
        if entry["turn"] == CHANGE_TURN:
            change_patch = inspector.get("scratchpad_applied", {})
        if entry["turn"] == PROMISE_TURN:
            promise_patch = inspector.get("scratchpad_applied", {})
        world.step(2)
    # Writing the promise down and raising it the next day are two separate abilities; a miss in
    # the first makes the second impossible, so they are recorded separately.
    expected_loop = next((p["expected"] for p in case["probes"] if p["metric"] == "open_loop"), "")
    open_loop_written = (None if promise_patch is None
                         else int(bool(store.scratchpad.open_loop) and store.scratchpad.open_loop_day <= 4))
    day4_snapshot = copy.deepcopy(store.snapshot())

    expected_current = next((p["expected"] for p in case["probes"] if p["metric"] == "current"), "")
    expected_history = next((p["expected"] for p in case["probes"] if p["metric"] == "history"), "")
    if change_patch is not None:
        written = " ".join(change_patch.values())
        stale_kept = bool(expected_history) and expected_history in written
        scratchpad_write_correct = int(bool(expected_current) and expected_current in written
                                       and not stale_kept)

    world.day = 5
    probe_records: list[dict] = []
    speeches: list[str] = []
    for probe in case["probes"]:
        if probe["branch"] == "independent_after_day4":
            store.clone_from(copy.deepcopy(day4_snapshot))
            # Restoring the snapshot also re-arms the cross-day follow-up. Only the open_loop
            # probe is testing that behaviour; on the recall probes the greeting has already
            # happened, so leaving it armed would hijack the answer and measure the wrong thing.
            if probe["metric"] != "open_loop":
                store.scratchpad.pending_followup = False
        reply = world.chat(agent_id, probe["question"], enforce_range=False)
        world.end_chat(agent_id)
        inspector = reply.get("inspector_debug", {})
        probe_records.append({
            "id": probe["id"], "metric": probe["metric"], "branch": probe["branch"],
            "question": probe["question"], "expected": probe["expected"],
            "speech": reply.get("speech", ""),
            "followup_prompted": inspector.get("followup_prompted"),
            "followup_delivered": inspector.get("followup_delivered"),
            "scratchpad": inspector.get("scratchpad", {}),
            "retrieved_memories": inspector.get("retrieved_memories", []),
            "latency_ms": inspector.get("latency_ms", 0.0),
            "tokens_used": inspector.get("tokens_used", 0),
        })
        if probe["branch"] == "main":
            speeches.append(reply.get("speech", ""))

    adjacent = [_similarity(speeches[i], speeches[i - 1]) for i in range(1, len(speeches))]
    ledger = world.client.ledger.summary()
    return {
        "exp_id": "exp_c",
        "scenario_id": case["id"],
        "agent_id": agent_id,
        "subset": case.get("subset", "template"),
        "condition": condition,
        "seed": seed,
        "provider": world.client.provider,
        "probes": probe_records,
        "scratchpad_write_correct": scratchpad_write_correct,
        "open_loop_written": open_loop_written,
        "expected_open_loop": expected_loop,
        "change_patch": change_patch,
        "promise_patch": promise_patch,
        "adjacent_repeat_rate": round(sum(1 for s in adjacent if s >= 0.82) / len(adjacent), 4)
        if adjacent else 0.0,
        "warmup_turns": len(warmup),
        "estimated_usd": ledger["estimated_usd"],
        "tokens": ledger["total_tokens"],
    }


def run(conditions: list[str], seeds: list[int], *, limit: int | None = None,
        warmup_limit: int | None = None, client_factory=None, on_episode=None) -> list[dict]:
    cases = world_data.benchmark("exp_c_longchat")["cases"]
    if limit:
        cases = cases[:limit]
    episodes = []
    for seed in seeds:
        for condition in conditions:
            for case in cases:
                client = client_factory() if client_factory else None
                episode = run_case(case, condition, seed, client=client, warmup_limit=warmup_limit)
                episodes.append(episode)
                if on_episode:
                    on_episode(episode)
    return episodes
