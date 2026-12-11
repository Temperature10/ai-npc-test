"""Offline conversations through the game entry point, including consecutive turns."""
import pytest

from backend.intents import Intent
from backend.lore import player_topic
from backend.memory_store import PlayerScratchpad
from backend.world_engine import WorldEngine


@pytest.fixture
def world():
    return WorldEngine(enable_encounters=False)


@pytest.mark.parametrize("name", ["阮梅", "阮·梅"])
def test_affection_then_acquaintance_in_the_same_conversation(world, name):
    def ask(text):
        return world.chat("herta", text, enforce_range=False)

    greeting = ask("我喜欢你")
    assert "谢谢" in greeting["speech"]
    assert "我喜欢你" not in greeting["speech"] and "样本柜" not in greeting["speech"]
    assert greeting["inspector_debug"]["scratchpad_applied"] == {}
    relation = ask(f"你认识{name}吗")
    assert relation["speech"].startswith("认识") and "阮·梅" in relation["speech"]
    assert "模拟宇宙" in relation["speech"] and "螺丝咕姆" not in relation["speech"]
    assert relation["action"] == "none"
    assert "模拟宇宙" in ask("你们一起做过什么？")["speech"]
    assert "记不清" in ask("你们怎么认识的？")["speech"]
    assert "没把握" in ask("你认识阮梅子吗？")["speech"]
    assert "模拟宇宙" not in ask("你们一起做过什么？")["speech"]


def test_relationship_fact_requires_an_accessible_memory(world):
    chapter = next(item for item in world.memories["herta"].items if "lore8" in item.topic_tags)
    chapter.seen_by.clear()
    reply = world.chat("herta", "你认识阮梅吗", enforce_range=False)
    assert "模拟宇宙" not in reply["speech"]
    assert any(item["id"] == chapter.mem_id for item in reply["inspector_debug"]["blocked_memories"])


def test_object_preference_and_npc_preference_keep_different_owners(world):
    def ask(text):
        return world.chat("herta", text, enforce_range=False)
    assert "preferences" in ask("我喜欢无糖清茶。")["inspector_debug"]["scratchpad_applied"]
    assert ask("我很喜欢你！")["inspector_debug"]["scratchpad_applied"] == {}
    assert "无糖清茶" not in ask("你喜欢什么？")["speech"]
    assert "无糖清茶" in ask("你还记得我喜欢什么吗？")["speech"]


def test_small_talk_stays_on_the_current_turn(world):
    def ask(text):
        return world.chat("herta", text, enforce_range=False)
    assert "大黑塔" in ask("你叫什么名字")["speech"]
    assert ask("你还在吗")["action"] == "none"
    status = ask("你在做什么")
    assert "工坊" in status["speech"] and "分析样本" in status["speech"]
    assert "联络官说" not in status["speech"]
    assert "不清楚" in ask("月球离地球多远？")["speech"]
    assert ask("哪里能买咖啡？")["target"] == "shop"


def test_bangboo_quotes_only_the_requested_product(world):
    for question, wanted, unrelated in [("茶点多少钱？", "50 币", "30 币"), ("咖啡呢？", "30 币", "50 币")]:
        reply = world.chat("bangboo", question, enforce_range=False)
        assert wanted in reply["speech"] and unrelated not in reply["speech"]
    assert world.client.ledger.summary()["total_calls"] == 0


@pytest.mark.parametrize(("opening", "follow_up"), [
    ("今天见面了。", True), ("又碰面啦。", True), ("你好，茶点该去哪里买？", False),
])
def test_reunion_follows_the_promise_only_for_a_greeting(world, opening, follow_up):
    world.chat("herta", "下次见面记得问我：相机修好了吗。", enforce_range=False)
    world.day += 1
    reply = world.chat("herta", opening, enforce_range=False)
    assert ("相机" in reply["speech"]) is follow_up
    if not follow_up:
        assert reply["target"] == "shop"


def test_affection_filters_a_misclassified_model_preference(world, monkeypatch):
    def respond(payload, *, kind):
        return Intent(speech="谢谢。", scratchpad_patch={"preferences": "我喜欢你"}), {"provider": "test"}
    monkeypatch.setattr(world.client, "complete", respond)
    reply = world.chat("herta", "我喜欢你", enforce_range=False)
    assert reply["inspector_debug"]["scratchpad_applied"] == {}


def test_pompom_switches_from_identity_to_rest_in_one_conversation(world):
    def ask(message):
        return world.chat("pompom", message, enforce_range=False)

    identity = ask("我是谁")
    rest = ask("我想去睡觉")
    assert "跨界万事屋联络官" in identity["speech"] and identity["action"] == "none"
    assert identity["inspector_debug"]["scratchpad"]["address_term"] == ""
    assert "观海木栈道" in rest["speech"] and (rest["action"], rest["target"]) == ("point_at", "bench")
    assert ask("帕姆，以后叫我小满吧。")["inspector_debug"]["scratchpad_applied"] == {"address_term": "小满"}
    assert "小满" in ask("你还记得我叫什么名字吗？")["speech"]
    replacement = ask("我叫阿七，你叫什么？")
    assert replacement["inspector_debug"]["scratchpad"]["address_term"] == "阿七"
    assert "阿七" in ask("我的身份是什么")["speech"]


@pytest.mark.parametrize(("message", "topic"), [
    ("我有点困了", "rest"), ("我想歇会儿", "rest"), ("你知道我是谁吗", "identity"),
    ("你是谁", ""), ("我是谁的朋友", ""), ("我不想睡觉", ""), ("我想去睡觉前先买杯咖啡", ""),
])
def test_player_questions_keep_the_original_speaker_and_intent(message, topic):
    assert player_topic(message) == topic


def test_a_model_cannot_rename_the_player_from_a_question(world, monkeypatch):
    store = world.memories["pompom"]
    store.scratchpad.address_term = "小满"
    def respond(payload, *, kind):
        return Intent(speech="你是联络官。", scratchpad_patch={"address_term": "我是谁"}), {"provider": "test"}
    monkeypatch.setattr(world.client, "complete", respond)
    for question in ("我是谁", "那请问，我叫小满吗？", "你知道我的名字吗？"):
        debug = world.chat("pompom", question, enforce_range=False)["inspector_debug"]
        assert debug["scratchpad_applied"] == {} and debug["scratchpad"]["address_term"] == "小满"


@pytest.mark.parametrize(("stored", "expected"), [("我是谁", ""), ("我是谁？", ""), ("谁", ""),
                                                 ("叫我阿七", "阿七"), ("小满", "小满")])
def test_old_scratchpads_keep_real_names_and_other_memories(stored, expected):
    pad = PlayerScratchpad.from_dict({"address_term": stored, "preferences": "清茶"})
    assert pad.address_term == expected and pad.preferences == "清茶"


def test_a_connection_fallback_does_not_become_the_previous_model_reply(world, monkeypatch):
    def disconnect(payload, *, kind):
        return Intent(speech="信号断了帕。"), {"provider": "deepseek", "degraded": True}
    store = world.memories["pompom"]
    world.chat("pompom", "我是谁", enforce_range=False)
    previous = store.recent_window()
    monkeypatch.setattr(world.client, "complete", disconnect)
    reply = world.chat("pompom", "我想去睡觉", enforce_range=False)
    assert reply["inspector_debug"]["status"] == "degraded" and store.recent_window() == previous
