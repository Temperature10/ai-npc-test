"""Reproduce the browser conditions headlessly: encounters on, time actually passing."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.world_engine import WorldEngine  # noqa: E402


def main() -> None:
    world = WorldEngine(seed=42, enable_encounters=True)
    world.step(400)
    print("tick", world.tick, "time", world.game_time_label())
    print("memory counts:", {k: len(v.items) for k, v in world.memories.items()})
    print(world.quests.accept("Q1_find_watch"))

    store = world.memories["zhongli"]
    query = "刚刚带东西离开的人去了哪里？"
    result = store.retrieve(query, world.tick, listener="player", epistemic_filter=True)
    print("\n-- zhongli top3 for:", query)
    for entry in result.memories:
        print(f"   {entry.score:.3f} [{entry.item.source_type}] {entry.item.text[:60]}")

    reply = world.chat("zhongli", query, enforce_range=False)
    print("zhongli:", reply["speech"][:90], "|", reply["action"], reply["target"])
    world.end_chat("zhongli")

    msg = "你捡到的那枚虚数怀表能还给我吗？"
    reply = world.chat("nicole", msg, enforce_range=False)
    gate = reply["inspector_debug"]["decision_gate"]
    print("nicole:", reply["speech"][:90], "|", reply["action"], reply["target"])
    print("gate:", gate)
    print("coins", world.player.coins, "inv", world.player.inventory)
    print("quests", world.quests.summary())


if __name__ == "__main__":
    main()
