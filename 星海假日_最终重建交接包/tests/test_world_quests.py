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
    assert world.quests.mainline_payload()[1]["stage"] == 1
    walk_to(world, "shop")
    assert world.buy("tea_snack")["ok"]
    assert world.quests.mainline_payload()[1]["stage"] == 2
    world.chat("zhongli", "这份茶点送给您。", offered_item_id="tea_snack", offer_mode="gift",
               enforce_range=False)
    assert world.quests.mainline_payload()[1]["stage"] == 3

    world.quests.accept("Q3_persuade_herta")
    world.chat("herta", "能把跨界探测仪借我用一下吗？", enforce_range=False)
    assert world.quests.mainline_payload()[2]["stage"] == 1
    walk_to(world, "shop")
    assert world.buy("iced_americano")["ok"]
    world.chat("herta", "我带了冰美式，能把探测仪借我吗？", offered_item_id="iced_americano",
               enforce_range=False)

    world.quests.accept("Q4_weekend_trip")
    result = world.run_roundtable("weekend_trip_01", moderator_mode="policy")

    assert sum(1 for vote in result["votes"] if vote["approve"]) == 4
    assert world.player.coins == 690
    assert sorted(world.player.inventory) == ["detector_device", "imaginary_watch"]
    assert world.agents["herta"].inventory.count("iced_americano") == 1
    assert len(world.quests.summary()["mainline_completed"]) == 4
    assert world.player.side_quest_coins_earned == 0


def test_roundtable_retry_reuses_receipt_and_rejects_changed_roster(world):
    first = world.run_roundtable(request_id="table-1")
    assert "blackboard_history" in first
    calls = len(world.client.ledger.calls)
    assert world.run_roundtable(request_id="table-1") == first
    other = ["zhongli", "herta", "hutao", "nicole"]
    assert world.run_roundtable(participants=other, request_id="table-1")["status_code"] == 409
    assert world.run_roundtable(participants=other + ["aventurine"])["status_code"] == 422
    assert len(world.client.ledger.calls) == calls == 15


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
    assert world.quests.checkin("shop")["error"] == "not_at_landmark"
    walk_to(world, "shop")
    result = world.quests.checkin()
    assert result["ok"] and result["reward_coins"] == 40
    assert world.player.side_quest_coins_earned == 40
    assert world.quests.mainline_coins_earned == 0


def test_checkin_requires_asking_someone_first(world):
    world.quests.accept("S1_facility_guide")
    walk_to(world, "shop")
    assert world.quests.checkin()["error"] == "ask_first"


def test_watch_directions_are_not_tea_shopping_directions(world):
    world.quests.accept("Q1_find_watch")
    world.quests.accept("S1_facility_guide")
    reply = world.chat("zhongli", "刚刚带东西离开的人去了哪里？", enforce_range=False)
    assert reply["target"] == "shop"
    assert not world.quests.side["S1_facility_guide"].clue_known
    world.chat("pompom", "哪里能买到佐茶的点心？", enforce_range=False)
    assert world.quests.side["S1_facility_guide"].clue_known


def test_walking_to_the_stale_venue_reports_the_relocation_notice(world):
    world.quests.accept("S2_event_dispatch")
    world.chat("herta", "下午那场奇物公开演示还在工坊办吗？", enforce_range=False)
    walk_to(world, "workshop")
    result = world.quests.checkin()
    assert result["error"] == "venue_moved"


def test_two_hop_relay_cannot_be_skipped(world):
    world.quests.accept("S3_follow_directions")
    world.teleport_player(*world.agents["pompom"].pos)
    reply = world.chat("pompom", "海风怪谈与落日留影会改到哪了？")
    assert reply["target"] == "cafe"
    world.end_chat()
    walk_to(world, "cafe")
    assert world.quests.checkin()["error"] == "skip_waypoint"


def test_tracking_a_side_quest_keeps_commission_access_and_retries_do_not_refocus(world):
    quests = world.quests
    quests.accept("Q1_find_watch")
    quests.accept("S2_event_dispatch")
    assert quests.chat_modifiers("nicole", "怀表")["authorized"]
    tracked = quests.accept("Q1_find_watch", request_id="track")
    assert tracked["already"] and quests.active_quest_id == "Q1_find_watch"
    quests.accept("S2_event_dispatch")
    assert quests.accept("Q1_find_watch", request_id="track") == tracked
    assert quests.active_quest_id == "S2_event_dispatch" and len(world.live_dispatches) == 1
    world.chat("nicole", "你捡到的那枚虚数怀表能还给我吗？", enforce_range=False)
    assert quests.mainline["Q1_find_watch"].completed
    assert not quests.chat_modifiers("nicole", "怀表")["authorized"]
    quests.accept("Q1_find_watch")
    assert quests.active_quest_id == "S2_event_dispatch"


def test_tracking_a_side_quest_does_not_block_the_detector_counteroffer(world):
    open_chapter_three(world)
    world.quests.accept("S1_facility_guide")
    reply = world.chat("herta", "能把跨界探测仪借我用一下吗？", enforce_range=False)
    assert reply["inspector_debug"]["decision_gate"]["decision"] == "COUNTER_OFFER"


def test_location_alone_does_not_reveal_a_dispatch_or_finish_a_different_quest(world):
    world.quests.accept("S2_event_dispatch")
    world.quests.accept("S3_follow_directions")
    assert world.chat("pompom", "中心海星喷泉怎么走？")["target"] == "fountain"
    world.end_chat()
    assert not world.snapshot()["live_dispatches"]
    walk_to(world, "fountain")
    assert world.quests.checkin()["error"] == "ask_first"
    assert world.quests.side["S3_follow_directions"].stage == 0
    assert world.player.side_quest_coins_earned == 0


def test_dispatch_requires_a_recalled_visible_source_even_for_correct_model_output(world, monkeypatch):
    from backend.intents import Intent

    def guess(payload, *, kind):
        return Intent(speech="改到中心海星喷泉了。", action="point_at", target="fountain"), {"provider": "test"}

    monkeypatch.setattr(world.client, "complete", guess)
    world.quests.accept("S2_event_dispatch")
    item = next(m for m in world.memories["herta"].items if m.source_type == "DISPATCH")
    item.seen_by.clear()
    question = "下午那场奇物公开演示还在工坊办吗？"
    world.chat("herta", question, enforce_range=False)
    assert not world.snapshot()["live_dispatches"]
    item.seen_by.append("herta")
    world.chat("herta", question, enforce_range=False)
    assert world.snapshot()["live_dispatches"][0]["event_id"] == "evt_curio_demo"
    walk_to(world, "fountain")
    assert world.quests.checkin()["reward_coins"] == 50


def test_relay_requires_both_residents_and_a_physical_waypoint_across_save(world):
    quest_id = "S3_follow_directions"
    question = "海风怪谈与落日留影会改到哪了？"
    world.quests.accept(quest_id)
    walk_to(world, "bench")
    assert world.chat("zhongli", question)["target"] == "fountain"
    world.end_chat()
    assert world.quests.side[quest_id].stage == 1
    assert world.quests.checkin("fountain")["error"] == "not_at_landmark"
    walk_to(world, "fountain")
    assert world.quests.side[quest_id].stage == 2

    resumed = WorldEngine(enable_encounters=False)
    resumed.load_dict(world.to_dict())
    assert resumed.chat("hutao", question)["target"] == "cafe"
    resumed.end_chat()
    state = resumed.quests.side[quest_id]
    assert state.asked_agents == ["zhongli", "hutao"] and state.stage == 3
    assert state.visited == ["ask@bench->fountain", "reach@fountain", "ask@fountain->cafe"]
    walk_to(resumed, "cafe")
    first = resumed.quests.checkin("cafe", request_id="finish")
    assert first["reward_coins"] == 60 and state.stage == 4
    assert resumed.quests.checkin("cafe", request_id="finish") == first
    assert resumed.player.side_quest_coins_earned == 60


def test_relay_cannot_be_confirmed_by_the_first_resident(world):
    world.quests.accept("S3_follow_directions")
    question = "海风怪谈与落日留影会改到哪了？"
    world.teleport_player(*world.map.approach_world("bench"))
    world.chat("pompom", question, enforce_range=False)
    world.end_chat()
    walk_to(world, "fountain")
    world.chat("pompom", question, enforce_range=False)
    assert not world.quests.side["S3_follow_directions"].clue_known


def test_legacy_side_progress_keeps_paid_rewards_and_pending_facility_directions(world):
    world.quests.accept("S1_facility_guide")
    world.chat("pompom", "想买点配茶的小点心，该往哪走？")
    saved = world.quests.to_dict()
    saved.pop("side_progress_version")
    saved["side"]["S1_facility_guide"]["stage"] = 2
    saved["side"]["S3_follow_directions"].update(accepted=True, completed=True, stage=2)
    world.quests.load_dict(saved)
    assert world.quests.side["S3_follow_directions"].stage == 4
    assert world.quests.side["S1_facility_guide"].stage == 1
    walk_to(world, "shop")
    assert world.quests.checkin("shop")["reward_coins"] == 40


def test_legacy_relay_keeps_a_single_identifiable_guide_and_arrival(world):
    saved = world.quests.to_dict()
    saved.pop("side_progress_version")
    saved["side"]["S3_follow_directions"].update(
        accepted=True, stage=1, asked_agents=["zhongli"],
        visited=["ask@bench->fountain", "reach@fountain"],
    )
    world.quests.load_dict(saved)
    assert world.quests.side["S3_follow_directions"].stage == 2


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
    world.step(staged["bubble_from"] - world.tick)
    texts = [item.text for item in world.memories["hutao"].items if item.source_type == "HEARSAY"]
    assert any("喷泉" in text for text in texts), texts
    reply = world.chat("hutao", "下午那场奇物公开演示还在工坊办吗？", enforce_range=False)
    assert "中心海星喷泉" in reply["speech"]
    assert "听旁人说" in reply["speech"] or "道听途说" in reply["speech"]
    assert world.quests.side["S2_event_dispatch"].clue_known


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

def test_encounter_delivery_is_physical_and_survives_reload(world):
    world.quests.accept("S2_event_dispatch")
    staged = world.force_encounter("hutao", "herta")
    assert staged["speaker"] == "herta"  # dispatch beats the first resident's public lore
    assert not world.gossip_told
    assert not any(m.source_type == "HEARSAY" for m in world.memories["hutao"].items)
    world.step()
    heard = world.memories["hutao"].items[-1]
    assert heard.source_type == "HEARSAY" and heard.seen_by == ["hutao"]
    assert world.agents["herta"].bubble_text in heard.text
    assert world.starbook[0]["location"] == "fountain"
    assert len(world.gossip_told) == 1 and not world.agents["hutao"].bubble_text
    assert not world.force_encounter("nicole", "aventurine")["ok"]
    world.step(world.encounter.reply_from - world.tick)
    assert world.agents["hutao"].bubble_text
    world.step(world.encounter.finish_at - world.tick)

    restored = WorldEngine(enable_encounters=False)
    restored.load_dict(world.to_dict())
    assert restored.gossip_told == world.gossip_told
    assert restored.agents["herta"].pair_cooldowns == world.agents["herta"].pair_cooldowns
    assert restored._topic_for(restored.agents["hutao"], restored.agents["herta"])[0] < 2
    assert restored.force_encounter("hutao", "aventurine")["ok"]
    restored.step()
    further = restored.memories["aventurine"].items[-1]
    assert further.event_id == heard.event_id and further.source_type == "HEARSAY"
    assert further.prompt_text().startswith("[道听途说，未经亲眼证实]")
    assert restored._topic_for(restored.agents["herta"], restored.agents["aventurine"])[0] < 2


def test_player_preempts_before_delivery_without_learning_or_posting(world):
    world.quests.accept("S2_event_dispatch")
    assert world.force_encounter("herta", "hutao")["ok"]
    posts = list(world.starbook)
    world.chat("hutao", "你好", enforce_range=False)
    world.step(5)
    assert not world.gossip_told and world.starbook == posts
    assert not any(m.source_type == "HEARSAY" for m in world.memories["hutao"].items)
    assert not world.agents["herta"].bubble_text


def test_gossip_rejects_private_stale_foreign_or_unseen_news(world):
    store = world.memories["hutao"]
    listener = world.agents["herta"]
    speaker = world.agents["hutao"]
    for fields in ({"seen_by": ["nicole"]}, {"private_with_player": True}, {"world_tag": "HSR"},
                   {"event_day": world.day - 1}, {"seen_by": ["hutao", "herta"]}):
        params = {"event_id": "sensitive", "event_day": world.day, **fields}
        store.add("活动临时改到喷泉", "WITNESS", 0, "Day 1", **params)
    rank, item = world._topic_for(speaker, listener)
    assert rank < 2
    assert item is None or item.source_type == "LORE"


def test_no_public_news_from_lore_or_small_talk(world):
    assert world.force_encounter("herta", "hutao")["ok"]
    posts = list(world.starbook)
    world.step()
    assert world.starbook == posts


def test_save_at_delivery_boundary_and_stale_background_future(world):
    from concurrent.futures import Future
    from unittest.mock import Mock

    world.quests.accept("S2_event_dispatch")
    future = Future()
    world.encounter_executor = Mock()
    world.encounter_executor.submit.return_value = future
    assert world.force_encounter("herta", "hutao")["ok"]
    world.step(2)
    assert not world.gossip_told
    paused = world.to_dict()
    world.chat("hutao", "你好", enforce_range=False)
    future.set_result("这条消息来晚了。")
    world.step()
    assert not world.gossip_told
    assert not any(m.source_type == "HEARSAY" for m in world.memories["hutao"].items)

    revived = WorldEngine(enable_encounters=False)
    revived.load_dict(paused)
    revived.step()
    assert len(revived.gossip_told) == 1
    after = revived.to_dict()
    revived.load_dict(after)
    revived.step()
    assert len([m for m in revived.memories["hutao"].items if m.source_type == "HEARSAY"]) == 1
    assert revived.agents["herta"].bubble_text


def test_hidden_dispatch_stays_off_public_events_until_disclosed(world):
    world.quests.accept("S2_event_dispatch")
    snapshot = world.snapshot()
    assert not snapshot["live_dispatches"]
    assert all("16:30" not in e["text"] for e in snapshot["events"])
    assert not any("16:30" in post["text"] for post in snapshot["starbook_feed"])
    assert world.force_encounter("herta", "hutao")["ok"]
    world.step()
    assert "16:30" in world.snapshot()["starbook_feed"][0]["text"]


def test_watch_handoff_invalidates_gossip_already_waiting_for_delivery(world):
    world.quests.accept("Q1_find_watch")
    world.chat("zhongli", "刚刚带东西离开的人去了哪里？", enforce_range=False)
    world.end_chat("zhongli")
    world.step(65)
    assert world.force_encounter("zhongli", "hutao")["ok"]
    assert world.encounter.topic.event_id == "watch-picked-up"
    world.chat("nicole", "你捡到的那枚虚数怀表能还给我吗？", enforce_range=False)
    assert "imaginary_watch" in world.player.inventory
    world.step()
    assert not world.encounter
    assert not any(m.event_id == "watch-picked-up" for m in world.memories["hutao"].items)


def test_debug_encounter_cannot_move_the_shopkeeper(world):
    pos = world.agents["bangboo"].pos
    assert not world.force_encounter("herta", "bangboo")["ok"]
    assert world.agents["bangboo"].pos == pos


def test_opening_chat_preempts_without_a_model_call_and_releases_only_its_target(world):
    world.quests.accept("S2_event_dispatch")
    world.force_encounter("herta", "hutao")
    calls = len(world.client.ledger.calls)
    a = world.agents["hutao"]
    world.teleport_player(*a.pos)
    first = world.begin_chat(a.id)
    assert first["ok"] and not world.encounter
    assert world.begin_chat(a.id) == first
    start = a.pos
    world.step(32)
    assert a.pos == start and a.state == "TALKING" and not world.gossip_told
    assert world.begin_chat("nicole").get("error") == "too_far"
    assert world.dialogue_target == a.id
    b = world.agents["herta"]
    assert world.begin_chat(b.id)["ok"] and not a.talking_to_player
    world.end_chat(a.id)
    assert world.dialogue_target == b.id and b.talking_to_player
    world.end_chat(b.id)
    assert world.dialogue_target is None and not b.talking_to_player
    assert len(world.client.ledger.calls) == calls
