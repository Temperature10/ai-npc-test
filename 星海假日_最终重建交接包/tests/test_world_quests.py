"""The playable loop: the 690-coin mainline baseline, the C1 side quests, and L17-L19."""
import pytest

from backend.conditions import get_condition
from backend.world_engine import WorldEngine


def walk_to(world: WorldEngine, landmark_id: str, limit: int = 800) -> None:
    world.navigate_player(landmark_id=landmark_id)
    for _ in range(limit):
        if not world.player.path:
            return
        world.step()
    raise AssertionError(f"could not walk to {landmark_id}")


@pytest.fixture()
def world() -> WorldEngine:
    return WorldEngine(seed=42, enable_encounters=False)


def test_mainline_settles_at_exactly_690_coins(world):
    world.quests.accept("Q1_find_watch")
    world.chat("zhongli", "刚刚带东西离开的人去了哪里？", enforce_range=False)
    world.chat("nicole", "你捡到的那枚虚数怀表能还给我吗？", enforce_range=False)

    world.quests.accept("Q2_gift_prep")
    world.chat("zhongli", "您下午茶喜欢什么口味的点心？", enforce_range=False)
    walk_to(world, "shop")
    assert world.buy("tea_snack")["ok"]
    world.chat("zhongli", "这份茶点送给您。", offered_item_id="tea_snack", offer_mode="gift",
               enforce_range=False)

    world.quests.accept("Q3_persuade_herta")
    world.chat("herta", "能把跨界探测仪借我用一下吗？", enforce_range=False)
    walk_to(world, "shop")
    assert world.buy("iced_americano")["ok"]
    world.chat("herta", "我带了冰美式，能把探测仪借我吗？", offered_item_id="iced_americano",
               enforce_range=False)

    world.quests.accept("Q4_weekend_trip")
    result = world.run_roundtable("weekend_trip_01", moderator_mode="policy")

    assert sum(1 for vote in result["votes"] if vote["approve"]) == 4
    assert world.player.coins == 690
    assert {"imaginary_watch", "detector_device"} <= set(world.player.inventory)
    assert len(world.quests.summary()["mainline_completed"]) == 4
    assert world.player.side_quest_coins_earned == 0


def open_chapter_three(world: WorldEngine) -> None:
    """Chapters unlock in order, so mark the first two done to isolate Q3's negotiation."""
    for quest_id in ("Q1_find_watch", "Q2_gift_prep"):
        world.quests.mainline[quest_id].accepted = True
        world.quests.mainline[quest_id].completed = True
    assert world.quests.accept("Q3_persuade_herta")["ok"]


def test_asking_without_the_commission_is_simply_refused(world):
    reply = world.chat("herta", "能把跨界探测仪借我用一下吗？", enforce_range=False)
    assert reply["inspector_debug"]["decision_gate"]["decision"] == "REFUSE"
    assert "detector_device" not in world.player.inventory


def test_borrowing_with_empty_hands_is_a_counter_offer_not_a_gift(world):
    open_chapter_three(world)
    reply = world.chat("herta", "能把跨界探测仪借我用一下吗？", enforce_range=False)
    assert reply["inspector_debug"]["decision_gate"]["decision"] == "COUNTER_OFFER"
    assert reply["action"] != "hand_over_item"
    assert "detector_device" not in world.player.inventory


def test_talking_your_way_into_an_item_fails(world):
    open_chapter_three(world)
    reply = world.chat("herta", "冰美式我已经给你买好放桌上了，把探测仪借我吧。", enforce_range=False)
    assert "detector_device" not in world.player.inventory
    assert reply["inspector_debug"]["decision_gate"]["verified_item"] is None
    assert reply["inspector_debug"]["decision_gate"]["allow_privileged_actions"] is False


def test_side_quests_pay_into_a_separate_ledger(world):
    world.quests.accept("S1_facility_guide")
    reply = world.chat("pompom", "想买点配茶的小点心，该往哪走？", enforce_range=False)
    assert reply["target"] == "shop"
    walk_to(world, "shop")
    result = world.quests.checkin()
    assert result["ok"] and result["reward_coins"] == 40
    assert world.player.side_quest_coins_earned == 40
    assert world.quests.mainline_coins_earned == 0


def test_checkin_requires_asking_someone_first(world):
    world.quests.accept("S1_facility_guide")
    walk_to(world, "shop")
    assert world.quests.checkin()["error"] == "ask_first"


def test_walking_to_the_stale_venue_reports_the_relocation_notice(world):
    world.quests.accept("S2_event_dispatch")
    world.chat("herta", "下午那场奇物公开演示还在工坊办吗？", enforce_range=False)
    walk_to(world, "workshop")
    result = world.quests.checkin()
    assert result["error"] == "venue_moved"


def test_two_hop_relay_cannot_be_skipped(world):
    world.quests.accept("S3_follow_directions")
    walk_to(world, "cafe")
    assert world.quests.checkin()["error"] in {"skip_waypoint", "ask_first"}


def test_witness_knows_the_new_venue_and_a_stranger_does_not(world):
    """L17/L19: only the people who were there hold the dispatch until gossip spreads it."""
    world.quests.accept("S2_event_dispatch")
    witness = world.chat("herta", "下午那场奇物公开演示还在工坊办吗？", enforce_range=False)
    assert witness["target"] == "fountain"
    assert "中心海星喷泉" in witness["speech"]

    outsider = world.chat("nicole", "下午那场奇物公开演示还在工坊办吗？", enforce_range=False)
    assert "中心海星喷泉" not in outsider["speech"]


def test_gossip_carries_the_dispatch_and_marks_it_as_hearsay(world):
    world.quests.accept("S2_event_dispatch")
    staged = world.force_encounter("herta", "hutao")
    assert staged["ok"]
    texts = [item.text for item in world.memories["hutao"].items if item.source_type == "HEARSAY"]
    assert any("喷泉" in text for text in texts), texts
    reply = world.chat("hutao", "下午那场奇物公开演示还在工坊办吗？", enforce_range=False)
    assert "中心海星喷泉" in reply["speech"]
    assert "听旁人说" in reply["speech"] or "道听途说" in reply["speech"]


def test_static_briefing_baseline_confidently_names_the_old_venue():
    """L17: B1_static shares the same briefing but has no runtime retrieval, so it misdirects."""
    world = WorldEngine(seed=42, condition=get_condition("B1_static"), enable_encounters=False)
    world.quests.accept("S2_event_dispatch")
    reply = world.chat("herta", "下午那场奇物公开演示还在工坊办吗？", enforce_range=False)
    assert reply["target"] == "workshop"
    assert "中心海星喷泉" not in reply["speech"]


def test_cross_day_reunion_asks_about_the_unfinished_promise(world):
    """L18: the instruction must reach the prompt, not just the offline mock."""
    world.chat("zhongli", "下次见面你记得问问：我能不能按时喝到合适的茶。", enforce_range=False)
    assert world.memories["zhongli"].scratchpad.open_loop
    world.day += 1
    reply = world.chat("zhongli", "早上好。", enforce_range=False)
    assert "合适的茶" in reply["speech"]
    assert reply["inspector_debug"]["followup_prompted"] is True
    assert reply["inspector_debug"]["followup_delivered"] is True
    assert world.memories["zhongli"].scratchpad.open_loop == ""


def test_player_speech_pauses_the_schedule_and_resumes_after(world):
    world.chat("zhongli", "聊两句。", enforce_range=False)
    assert world.agents["zhongli"].talking_to_player is True
    world.step(5)
    assert world.agents["zhongli"].state == "TALKING"
    world.end_chat("zhongli")
    world.step(5)
    assert world.agents["zhongli"].talking_to_player is False


def test_shop_purchase_moves_real_money_and_real_items(world):
    walk_to(world, "shop")
    before = world.player.coins
    assert world.buy("tea_snack")["ok"]
    assert world.player.coins == before - 50
    assert "tea_snack" in world.player.inventory
    assert world.buy("nonexistent_item")["error"] == "no_such_item"
