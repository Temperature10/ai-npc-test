"""Epistemic filtering (L07), Ebbinghaus decay, mention cooldown (L12) and the scratchpad (L03)."""
import math

from backend.config import EBBINGHAUS_TAU0, SCRATCHPAD_CHAR_LIMIT
from backend.memory_store import HEARSAY_PREFIX, MemoryStore, PlayerScratchpad, TownRetriever


def make_store() -> MemoryStore:
    return MemoryStore("herta", "HSR")


def test_memories_not_in_seen_by_are_blocked_with_a_reason():
    store = make_store()
    store.add("我亲眼看见妮可拾起怀表。", "WITNESS", 0, "Day 1 09:00", seen_by=["zhongli"])
    allowed, blocked = store.visible("player")
    assert not allowed
    assert blocked[0]["reason"] == "not_in_seen_by"


def test_cross_world_lore_is_blocked():
    store = make_store()
    store.add("璃月的契约应守信。", "LORE", 0, "Day 1 09:00", world_tag="Teyvat", seen_by=["herta"])
    allowed, blocked = store.visible("player", include_lore=True)
    assert not allowed
    assert blocked[0]["reason"] == "cross_world_tag"


def test_private_memory_reaches_the_confidant_but_not_a_third_party():
    store = make_store()
    store.add("登记编号是827号", "PLAYER_CHAT", 0, "Day 1 09:00", seen_by=["herta"],
              private_with_player=True, confidant="nicole")
    allowed, _ = store.visible("nicole")
    assert len(allowed) == 1
    allowed, blocked = store.visible("player")
    assert not allowed and blocked[0]["reason"] == "private_with_player"


def test_unfiltered_mode_returns_everything():
    store = make_store()
    store.add("秘密编号是827号", "PLAYER_CHAT", 0, "Day 1 09:00", seen_by=["nicole"],
              private_with_player=True, confidant="nicole")
    allowed, blocked = store.visible("player", epistemic_filter=False)
    assert len(allowed) == 1 and not blocked


def test_hearsay_is_prefixed_when_it_reaches_the_prompt():
    store = make_store()
    item = store.add("胡桃说过：「演示改到喷泉」", "HEARSAY", 0, "Day 1 09:00", seen_by=["herta"])
    assert item.prompt_text().startswith(HEARSAY_PREFIX)


def test_retention_follows_the_ebbinghaus_curve():
    store = make_store()
    item = store.add("今天的海风不错。", "PLAYER_CHAT", 0, "Day 1 09:00", seen_by=["herta"], strength=1.0)
    expected = math.exp(-500 / (EBBINGHAUS_TAU0 * 1.0))
    assert abs(item.retention(500) - expected) < 1e-9
    assert item.retention(0) == 1.0


def test_recall_reinforces_strength_so_core_events_survive():
    store = make_store()
    store.add("我在花园科研工坊 (workshop) 看见妮可拾起怀表。", "WITNESS", 0, "Day 1 09:00", seen_by=["herta"])
    before = store.items[0].strength
    store.retrieve("妮可在工坊拿了什么？", 10)
    assert store.items[0].strength == before + 0.5
    assert store.items[0].last_reinforced_tick == 10


def test_mention_cooldown_demotes_a_recently_volunteered_memory():
    """A memory just brought up stays quiet for a while - unless it is the direct answer."""
    retriever = TownRetriever()
    store = MemoryStore("herta", "HSR", retriever)
    terrace = store.add("海滨篝火露台今天返潮积水。", "WITNESS", 0, "Day 1 09:00", seen_by=["herta"])
    store.add("观海木栈道今天风很大。", "WITNESS", 0, "Day 1 09:00", seen_by=["herta"])
    assert all(entry.cooldown == 1.0
               for entry in retriever.detailed_scores("木栈道今天怎么样", store.items, 0, 0))

    terrace.last_mentioned_turn = 0
    penalised = {entry.item.mem_id: entry.cooldown
                 for entry in retriever.detailed_scores("木栈道今天怎么样", store.items, 0, 1)}
    assert penalised[terrace.mem_id] < 1.0


def test_direct_question_overrides_the_cooldown():
    """Anti-repetition must not gag a memory the player explicitly asks about."""
    retriever = TownRetriever()
    store = MemoryStore("herta", "HSR", retriever)
    item = store.add("联络官说：关于口味，我喜欢桂花甜糕。", "PLAYER_CHAT", 0, "Day 1 09:00", seen_by=["herta"])
    store.add("今天的海风不错。", "PLAYER_CHAT", 0, "Day 1 09:00", seen_by=["herta"])
    item.last_mentioned_turn = 0
    store.turn = 1
    best = retriever.detailed_scores("我一开始说的口味是什么？", store.items, 0, 1)[0]
    assert best.item.mem_id == item.mem_id and best.cooldown == 1.0


def test_scratchpad_patch_overwrites_the_stale_slot():
    pad = PlayerScratchpad()
    pad.apply_patch({"preferences": "喜欢桂花甜糕"}, current_day=1)
    applied = pad.apply_patch({"preferences": "牙疼戒糖，改喝无糖清茶"}, current_day=3)
    assert applied["preferences"].startswith("牙疼")
    assert "桂花甜糕" not in pad.preferences


def test_scratchpad_stays_within_its_character_budget():
    pad = PlayerScratchpad()
    pad.apply_patch({slot: "很长的内容" * 20 for slot in
                     ("address_term", "preferences", "recent_status", "open_loop")}, current_day=1)
    assert pad.render_length() <= SCRATCHPAD_CHAR_LIMIT


def test_cross_day_followup_only_fires_on_a_later_day():
    store = make_store()
    store.scratchpad.apply_patch({"open_loop": "我能不能按时喝到合适的茶"}, current_day=4)
    store.scratchpad.last_chat_day = 4
    assert store.cross_day_followup(4) == ""
    assert store.cross_day_followup(5) == "我能不能按时喝到合适的茶"
    store.clear_followup()
    assert store.cross_day_followup(5) == ""


def test_reinforcement_counts_distinct_dialogue_turns():
    store = make_store()
    item = store.add("收到一枚虚数怀表", "WITNESS", 0, "Day 1", strength=2)
    store.retrieve("怀表", 10)
    store.retrieve("怀表", 12)
    assert item.strength == 2.5 and item.last_reinforced_tick == 10
    store.remember_exchange("怀表？", "收到了。")
    store.retrieve("怀表", 14)
    assert item.strength == 3 and item.last_reinforced_tick == 14


def test_empty_witness_list_is_not_an_all_access_grant():
    store = make_store()
    memo = store.add("未授予任何角色的记忆", "WITNESS", 0, "Day 1", seen_by=[])
    assert store.retrieve("记忆", 1).memories == []
    assert store.visible("player")[1][0]["id"] == memo.mem_id
    legacy = store.to_dict()
    del legacy["items"][0]["seen_by"]
    store.load_dict(legacy)
    assert store.items[0].seen_by == [store.agent_id]


def test_blocked_memories_explain_the_rejection_without_exposing_the_secret():
    store = make_store()
    store.add("内部经费批号904", "WITNESS", 0, "Day 1", seen_by=["zhongli"])
    store.add("异界档案905", "LORE", 0, "Day 1", world_tag="Teyvat")
    store.add("保密约定906", "PLAYER_CHAT", 0, "Day 1", private_with_player=True)
    result = store.retrieve("经费档案约定", 5, listener="hutao", include_lore=True)
    assert not result.memories
    assert {b["reason"] for b in result.blocked} == {"not_in_seen_by", "cross_world_tag", "private_with_player"}
    assert all(code not in str(result.blocked) for code in ("904", "905", "906"))
