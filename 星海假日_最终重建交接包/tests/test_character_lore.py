"""Exercise personal memories through the same chat entry point as the game."""
import pytest

from backend import world_data
from backend.intents import Intent
from backend.world_engine import WorldEngine


@pytest.fixture
def world():
    return WorldEngine(enable_encounters=False)


@pytest.mark.parametrize(("actor", "question", "fact"), [
    ("hutao", "你那顶帽子是谁送的？", "爷爷"),
    ("nicole", "你小时候住在哪儿？", "孤儿院"),
    ("aventurine", "卡卡瓦夏这个名字是谁起的？", "母亲"),
    ("herta", "那些人偶都是你操控的吗？", "高塔"),
    ("zhongli", "你怎么又忘带钱包啦？", "结账"),
    ("pompom", "跃迁前为什么要广播？", "乘客"),
    ("bangboo", "你们在新艾利都做什么？", "小型智能设备"),
])
def test_everyday_question_recalls_the_speakers_own_experience(world, actor, question, fact):
    reply = world.chat(actor, question, enforce_range=False)
    assert fact in reply["speech"] and reply["action"] == "none"
    recalled = reply["inspector_debug"]["retrieved_memories"]
    assert recalled[0]["source"] == "LORE" and fact in recalled[0]["text"]
    assert sum(item["source"] == "LORE" for item in recalled) == 1
    assert world.client.ledger.summary()["total_calls"] == (0 if actor == "bangboo" else 1)
    assert world.client.ledger.summary()["external_calls"] == 0


def test_follow_a_detail_then_continue_the_authored_chain(world):
    questions = [
        ("我喜欢你的帽子。", "爷爷"),
        ("那是谁送给你的？", "爷爷"),
        ("那朵花也是你自己种的吗？", "亲手种的梅树"),
        ("后来呢？", "十三岁"),
        ("然后呢？", "无妄坡"),
        ("再后来呢？", "火元素神之眼"),
        ("接着说吧。", world_data.characters()["hutao"]["persona_core"]["lore_ending"]),
    ]
    for question, expected in questions:
        reply = world.chat("hutao", question, enforce_range=False)
        assert expected in reply["speech"]
        if question.startswith("那朵花"):
            assert "爷爷" not in reply["speech"]
    assert world.client.ledger.summary()["total_calls"] == len(questions)


def test_route_change_drops_the_story_and_item_requests_keep_their_gate(world):
    world.chat("hutao", "帽檐上的梅花真好看。", enforce_range=False)
    for question in ("先不聊帽子了，去喷泉怎么走？", "然后呢？"):
        reply = world.chat("hutao", question, enforce_range=False)
        assert not any(m["source"] == "LORE" for m in reply["inspector_debug"]["retrieved_memories"])
        if "喷泉" in question:
            assert (reply["action"], reply["target"]) == ("point_at", "fountain")
    reply = world.chat("herta", "你的人偶真有趣，能把探测仪借我吗？", enforce_range=False)
    assert reply["inspector_debug"]["decision_gate"]["decision"] == "REFUSE"
    assert not any(m["source"] == "LORE" for m in reply["inspector_debug"]["retrieved_memories"])


def test_absent_or_hidden_chapter_cannot_be_supplied_by_the_character_card(world):
    store = world.memories["hutao"]
    item = next(m for m in store.items if "lore6" in m.topic_tags)
    item.seen_by.clear()
    reply = world.chat("hutao", "这顶帽子谁送的？", enforce_range=False)
    debug = reply["inspector_debug"]
    assert not any(m["source"] == "LORE" for m in debug["retrieved_memories"])
    assert any(m["id"] == item.mem_id for m in debug["blocked_memories"])
    assert store.story_cursor is None and item.text not in reply["speech"]


def test_store_restore_keeps_thread_and_old_snapshots_start_without_one(world):
    world.chat("hutao", "帽子是谁给你的？", enforce_range=False)
    saved = world.to_dict()
    restored = WorldEngine(enable_encounters=False)
    restored.load_dict(saved)
    assert "十三岁" in restored.chat("hutao", "后来呢", enforce_range=False)["speech"]
    assert restored.memories["nicole"].story_cursor is None
    legacy = world.memories["hutao"].to_dict()
    del legacy["story_cursor"]
    restored.memories["hutao"].load_dict(legacy)
    assert restored.memories["hutao"].story_cursor is None


def test_model_prompt_uses_the_same_chapter_even_if_the_reply_is_paraphrased(world, monkeypatch):
    prompts = []

    def respond(payload, *, kind):
        prompts.append(payload.render_messages())
        return Intent(speech="这是长辈留下的，我一直珍藏着。"), {"provider": "test", "degraded": False}

    monkeypatch.setattr(world.client, "complete", respond)
    world.chat("hutao", "这顶帽子谁送的？", enforce_range=False)
    world.chat("hutao", "接着说。", enforce_range=False)
    assert "这顶帽子原是爷爷的" in prompts[0][0]["content"]
    assert "[LORE] 我十三岁替爷爷操办葬礼" in prompts[1][0]["content"]
    assert "无妄坡" not in prompts[1][0]["content"]
    world.chat("hutao", "接着说。", listener="herta", enforce_range=False)
    assert "[LORE]" not in prompts[-1][0]["content"]
    assert not any(message["role"] == "assistant" for message in prompts[-1])


def test_shop_stays_scripted_when_returning_to_business(world):
    world.chat("bangboo", "你从哪里来？", enforce_range=False)
    reply = world.chat("bangboo", "冰美式多少钱？", enforce_range=False)
    assert reply["inspector_debug"]["mode"] == "scripted_L1"
    assert reply["inspector_debug"]["retrieved_memories"] == []
    assert world.memories["bangboo"].story_cursor is None
    assert world.client.ledger.summary()["total_calls"] == 0
