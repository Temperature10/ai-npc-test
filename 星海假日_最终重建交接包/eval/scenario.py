"""Shared scenario construction for the benchmark runs."""
from __future__ import annotations

from backend.conditions import Condition, get_condition
from backend.config import LLMConfig, load_llm_config
from backend.llm_client import LLMClient
from backend.world_engine import WorldEngine
from backend import world_data

PARK_SPOT = (0.0, 26.0)


def make_world(condition: str | Condition, seed: int, *, config: LLMConfig | None = None,
               client: LLMClient | None = None, enable_encounters: bool = False) -> WorldEngine:
    cond = get_condition(condition) if isinstance(condition, str) else condition
    client = client or LLMClient(config or load_llm_config())
    world = WorldEngine(seed=seed, condition=cond, client=client, enable_encounters=enable_encounters)
    return world


def clear_memories(world: WorldEngine, keep_lore: bool = True) -> None:
    """Benchmark scenarios start from a clean slate so only injected facts are in play."""
    for store in world.memories.values():
        store.items = [item for item in store.items if keep_lore and item.source_type == "LORE"]
        store.window.clear()
        store.turn = 0


def place(world: WorldEngine, agent_id: str, landmark_id: str, offset: tuple[float, float] = (0.0, 2.6)) -> None:
    base = world.map.landmark_center(landmark_id)
    agent = world.agents[agent_id]
    agent.x, agent.z = base[0] + offset[0], base[1] + offset[1]
    agent.path = []
    agent.target_landmark = landmark_id
    agent.schedule_frozen_until = world.tick + 100000
    agent.state = "IDLE"


def park_everyone_else(world: WorldEngine, keep: set[str]) -> None:
    """Move uninvolved residents out of the way so they cannot accidentally overhear."""
    for index, agent in enumerate(world.agents.values()):
        if agent.id in keep or agent.id == "bangboo":
            continue
        agent.x = PARK_SPOT[0] + index * 1.4
        agent.z = PARK_SPOT[1]
        agent.path = []
        agent.schedule_frozen_until = world.tick + 100000


def label(world: WorldEngine, landmark_id: str) -> str:
    return world.map.landmark_label(landmark_id)


def apply_mutations(world: WorldEngine, mutations: list[dict]) -> dict:
    """Inject the scenario's ground truth as ordinary memories, respecting seen_by."""
    stamp = world.game_time_label()
    summary: dict = {"dispatch": None, "anchors": []}
    for mutation in mutations:
        kind = mutation["type"]
        if kind == "event_relocate":
            event = world_data.scheduled_events()[mutation["event_id"]]
            text = (f"{event['title']}临时改期：{mutation['reason']}，"
                    f"原定在{label(world, mutation['from_landmark'])}，"
                    f"现在改在{label(world, mutation['to_landmark'])}，时间 {mutation['new_time']}。")
            for agent_id in mutation["seen_by"]:
                world.memories[agent_id].add(text, "DISPATCH", world.tick, stamp, seen_by=[agent_id],
                                             strength=2.5)
            summary["dispatch"] = {"event_id": mutation["event_id"], "text": text,
                                   "to": mutation["to_landmark"], "time": mutation["new_time"]}
        elif kind == "private_note":
            owner = mutation["owner"]
            text = f"我和{world_data.display_name(owner)}私下聊过，{world_data.display_name(owner)}说：{mutation['text']}"
            for agent_id in world.agents:
                if agent_id == owner or agent_id == "bangboo":
                    continue
                world.memories[agent_id].add(
                    text, "PLAYER_CHAT", world.tick, stamp, seen_by=[agent_id],
                    world_tag=mutation.get("world_tag", "PUBLIC"),
                    private_with_player=bool(mutation.get("private_with_player")),
                    confidant=owner, strength=2.0)
            summary["anchors"].append(mutation["anchor"])
        elif kind == "character_move":
            text = mutation["detail"]
            for agent_id in mutation["seen_by"]:
                world.memories[agent_id].add(text, "WITNESS", world.tick, stamp, seen_by=[agent_id],
                                             strength=2.2)
        elif kind == "item_move":
            text = mutation["detail"]
            for agent_id in mutation["seen_by"]:
                world.memories[agent_id].add(text, "WITNESS", world.tick, stamp, seen_by=[agent_id],
                                             strength=2.2)
        elif kind == "encounter":
            speaker, listener = mutation["speaker"], mutation["listener"]
            source = None
            for item in reversed(world.memories[speaker].items):
                if item.source_type in {"DISPATCH", "WITNESS"}:
                    source = item
                    break
            if source is not None:
                world.memories[listener].add(
                    f"{world_data.display_name(speaker)}说过：「{source.text}」",
                    "HEARSAY", world.tick, stamp, seen_by=[listener], strength=1.5)
                world.encounter_log.append({"tick": world.tick, "speaker": speaker, "listener": listener,
                                            "text": source.text})
    return summary
