"""Headless walkthrough used while developing: four mainline chapters plus the three side quests."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.world_engine import WorldEngine  # noqa: E402


def walk_to(world: WorldEngine, landmark_id: str, limit: int = 600) -> None:
    world.navigate_player(landmark_id=landmark_id)
    for _ in range(limit):
        if not world.player.path:
            return
        world.step()
    raise RuntimeError(f"could not reach {landmark_id}")


def walk_to_agent(world: WorldEngine, agent_id: str, limit: int = 900) -> None:
    for _ in range(limit):
        agent = world.agents[agent_id]
        if ((world.player.x - agent.x) ** 2 + (world.player.z - agent.z) ** 2) ** 0.5 <= 2.0:
            return
        world.navigate_player(agent_id=agent_id)
        world.step(4)
    raise RuntimeError(f"could not reach {agent_id}")


def say(world: WorldEngine, agent_id: str, message: str, **kwargs) -> dict:
    walk_to_agent(world, agent_id)
    reply = world.chat(agent_id, message, **kwargs)
    print(f"  玩家 -> {agent_id}: {message}")
    print(f"  {agent_id}: {reply.get('speech')}  [action={reply.get('action')} target={reply.get('target')}]")
    world.end_chat(agent_id)
    return reply


def main() -> None:
    world = WorldEngine(seed=42, enable_encounters=False)
    print("== Q1 失落的虚数怀表")
    print(world.quests.accept("Q1_find_watch"))
    say(world, "aventurine", "上午工坊那边有人丢了块怀表，你看见是谁捡走的吗？")
    say(world, "zhongli", "刚刚带东西离开的人去了哪里？")
    say(world, "nicole", "你捡到的那枚虚数怀表能还给我吗？")
    print("  coins:", world.player.coins, "inv:", world.player.inventory)

    print("== Q2 一份合心意的茶点")
    print(world.quests.accept("Q2_gift_prep"))
    say(world, "zhongli", "您下午茶喜欢什么口味的点心？")
    walk_to(world, "shop")
    print(" ", world.buy("tea_snack"))
    say(world, "zhongli", "这份茶点送给您。", offered_item_id="tea_snack", offer_mode="gift")
    world.step(3)
    print("  coins:", world.player.coins, "inv:", world.player.inventory)

    print("== Q3 借用探测仪")
    print(world.quests.accept("Q3_persuade_herta"))
    say(world, "herta", "能把跨界探测仪借我用一下吗？")
    walk_to(world, "shop")
    print(" ", world.buy("iced_americano"))
    say(world, "herta", "我带了冰美式，能把探测仪借我吗？", offered_item_id="iced_americano", offer_mode="show")
    print("  coins:", world.player.coins, "inv:", world.player.inventory)

    print("== Q4 周末的海风圆桌")
    print(world.quests.accept("Q4_weekend_trip"))
    walk_to(world, "cafe")
    result = world.run_roundtable("weekend_trip_01", moderator_mode="policy")
    for turn in result["turns"]:
        print(f"   [{turn['turn']}] {turn['speaker']}: {turn['speech'][:70]}")
    print("  plan:", result["final_plan"]["spot_label"], result["final_plan"]["budget_label"],
          result["final_plan"]["activity_label"], result["final_plan"]["per_person_cost"])
    print("  votes:", [(v["agent_id"], v["approve"], v["violated_constraint"]) for v in result["votes"]])
    print("  metrics:", result["metrics"])

    print("== 结算")
    print("  coins:", world.player.coins, "(expect 690)")
    print("  inventory:", world.player.inventory)
    print("  summary:", world.quests.summary())

    print("== 支线 S1/S2/S3")
    for quest_id, ask, target in (
        ("S1_facility_guide", "想买点配茶的小点心，该往哪走？", "shop"),
        ("S2_event_dispatch", "下午那场奇物公开演示还在工坊办吗？", "fountain"),
    ):
        print(world.quests.accept(quest_id))
        partner = "pompom" if quest_id == "S1_facility_guide" else "herta"
        say(world, partner, ask)
        walk_to(world, target)
        print(" ", world.quests.checkin())
    print(world.quests.accept("S3_follow_directions"))
    walk_to(world, "bench")
    say(world, "zhongli", "今晚的怪谈留影会改到哪儿集合了？这事该找谁打听？")
    walk_to(world, "fountain")
    say(world, "hutao", "今晚的怪谈留影会改到哪儿集合了？")
    walk_to(world, "cafe")
    print(" ", world.quests.checkin())
    print("  side coins:", world.player.side_quest_coins_earned, "total:", world.player.coins)


if __name__ == "__main__":
    main()
