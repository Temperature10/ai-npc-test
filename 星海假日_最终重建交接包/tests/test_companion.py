"""Offline companion journeys through the normal chat, action and movement pipeline."""
import json

import pytest

from backend.config import FOLLOW_LEASE_TICKS, INTERACT_RANGE, LLMConfig
from backend.geometry import distance
from backend.intents import Intent
from backend.llm_client import LLMClient
from backend.navigation import path_world
from backend.world_engine import WorldEngine


def new_world():
    return WorldEngine(seed=42, enable_encounters=False, client=LLMClient(LLMConfig(provider="mock")))


@pytest.fixture
def world():
    return new_world()


def resume(world):
    restored = new_world()
    restored.load_dict(json.loads(json.dumps(world.to_dict())))
    return restored


def advance_until(world, done, limit=FOLLOW_LEASE_TICKS):
    for _ in range(limit):
        world.step()
        if done():
            return
    pytest.fail(f"Unmet condition at tick {world.tick}: {world.companion!r}")


def walks(world, agent_id="pompom"):
    return [m for m in world.memories[agent_id].items if "shared_walk" in m.topic_tags]


def invite(world, agent_id="pompom", destination="bench"):
    message = f"带我去{world.map.landmark_name(destination)}吧" if destination else "能陪我走走吗？"
    reply = world.chat(agent_id, message)
    assert (reply["action"], reply["target"]) == ("follow_player", destination or "player")
    world.end_chat()


def test_free_follow_starts_after_chat_and_catches_up_without_extra_calls(world):
    guide = world.agents["pompom"]
    start = guide.pos
    reply = world.chat(guide.id, "帕姆，能陪我走走吗？")
    assert (reply["action"], reply["target"]) == ("follow_player", "player")
    world.step(7)
    assert guide.pos == start and guide.state == "TALKING"
    assert world.companion.remaining_ticks == FOLLOW_LEASE_TICKS
    world.end_chat()
    world.navigate_player(landmark_id="bench")
    advance_until(world, lambda: not world.player.path)
    assert guide.state == "FOLLOW" and guide.pos != start
    assert distance(guide.pos, world.player.pos) > INTERACT_RANGE
    advance_until(world, lambda: distance(guide.pos, world.player.pos) <= INTERACT_RANGE)
    assert world.end_companion(guide.id)["ok"]
    assert not guide.path and world.snapshot()["companion"] is None
    assert not walks(world)
    assert len(world.client.ledger.calls) == 1 and not world.client.ledger.external_calls


def test_guide_waits_for_lagging_player_then_continues_after_resume(world):
    invite(world)
    guide = world.agents["pompom"]
    advance_until(world, lambda: guide.state == "WAITING")
    assert distance(guide.pos, world.player.pos) > 5
    stopped = guide.pos
    world.step(5)
    assert guide.pos == stopped and not walks(world)

    restored = resume(world)
    assert restored.snapshot()["companion"] == world.snapshot()["companion"]
    guide = restored.agents["pompom"]
    restored.step()
    assert guide.pos == stopped and guide.state == "WAITING"
    restored.navigate_player(agent_id=guide.id)
    advance_until(restored, lambda: guide.state == "GUIDING")
    assert guide.pos != stopped
    # Follow the guide's observed positions. The player never receives the final goal.
    for _ in range(restored.companion.remaining_ticks):
        if distance(guide.pos, restored.player.pos) > 1.5:
            restored.navigate_player(agent_id=guide.id)
        restored.step()
        if not restored.companion:
            break
    goal = restored.map.approach_world("bench")
    assert not restored.companion and len(walks(restored)) == 1
    assert distance(guide.pos, goal) <= 0.3 and distance(restored.player.pos, goal) <= INTERACT_RANGE
    assert len(restored.client.ledger.calls) == 1


def test_only_a_joint_arrival_creates_one_private_memory_recalled_next_day(world):
    # Start two grid steps from the approach, near enough to lead but outside the arrival radius.
    goal = world.map.approach_world("fountain")
    start = path_world(world.map, world.player.pos, goal)[-3]
    guide = world.agents["pompom"]
    guide.x, guide.z = start
    world.teleport_player(*start)
    invite(world, destination="fountain")
    advance_until(world, lambda: guide.state == "WAITING")
    assert distance(guide.pos, goal) <= 0.3 and distance(world.player.pos, goal) > INTERACT_RANGE
    assert not walks(world)
    world.navigate_player(landmark_id="fountain")
    advance_until(world, lambda: world.companion is None)
    world.step(5)
    memory, = walks(world)
    assert memory.source_type == "WITNESS" and memory.event_location == "fountain"
    assert memory.private_with_player and memory.seen_by == [guide.id]
    assert not walks(world, "hutao")

    restored = resume(world)
    restored.minute = 1439
    restored.step()
    assert restored.day == 2 and len(walks(restored)) == 1
    question = "我们上次一起去了哪里？"
    private = restored.memories[guide.id].retrieve(question, restored.tick, listener="hutao").inspector()
    assert all(m["id"] != memory.mem_id for m in private["retrieved_memories"])
    assert any(m["id"] == memory.mem_id and m["reason"] == "private_with_player"
               for m in private["blocked_memories"])
    assert len(restored.client.ledger.calls) == 1
    reply = restored.chat(guide.id, question)
    assert reply["inspector_debug"]["retrieved_memories"][0]["id"] == memory.mem_id
    assert world.map.landmark_name("fountain") in reply["speech"]
    assert len(restored.client.ledger.calls) == 2


def test_switching_guides_rejects_a_late_cancel_and_clears_the_old_route(world):
    invite(world)
    world.step(2)
    first = world.agents["pompom"]
    assert first.path
    world.teleport_player(*world.agents["herta"].pos)
    invite(world, "herta", destination="")
    assert not first.path and first.state == "IDLE"
    assert not world.end_companion(first.id)["ok"]
    assert world.companion.agent_id == "herta"
    assert world.end_companion("herta")["ok"]
    assert not world.end_companion("herta")["ok"]
    assert not walks(world) and not walks(world, "herta")


def test_talking_to_a_third_resident_pauses_both_the_walk_and_the_countdown(world):
    invite(world)
    guide = world.agents["pompom"]
    world.step(2)
    position, remaining = guide.pos, world.companion.remaining_ticks
    other = world.agents["hutao"]
    other.x, other.z = world.player.pos
    assert world.begin_chat(other.id)["ok"]
    world.step(10)
    assert guide.state == "WAITING" and guide.pos == position
    assert world.companion.remaining_ticks == remaining
    world.end_chat()
    world.step()
    assert guide.state == "GUIDING" and guide.pos != position
    assert world.companion.remaining_ticks == remaining - 1
    assert len(world.client.ledger.calls) == 1


def test_unfinished_journey_expires_without_credit_or_new_calls(world):
    invite(world)
    world.step(FOLLOW_LEASE_TICKS + 1)
    assert not world.companion and not walks(world)
    assert len(world.client.ledger.calls) == 1


@pytest.mark.parametrize("trip", [
    None, {"agent_id": "missing"}, {"agent_id": "bangboo"},
    {"agent_id": "pompom", "destination": "missing"},
])
def test_legacy_or_invalid_companion_save_does_not_start_a_walk(world, trip):
    saved = world.to_dict()
    if trip is None:
        saved.pop("companion")
    else:
        saved["companion"] = trip
    world.load_dict(saved)
    world.step()
    assert world.companion is None


@pytest.mark.parametrize("message,action,target,reason", [
    ("带我去观海木栈道吧", "hand_over_item", "detector_device", "action_not_allowed_here"),
    ("带我去观海木栈道吧", "follow_player", "cafe", "walk_target_mismatch"),
    ("陪我走走", "follow_player", "missing", "walk_target_mismatch"),
    ("带我去不存在的地标", "follow_player", "player", "action_not_allowed_here"),
    ("你好", "follow_player", "player", "action_not_allowed_here"),
    ("你好", "move_to", "missing", "unknown_target_id"),
])
def test_model_cannot_change_consent_destination_or_items(world, monkeypatch, message, action, target, reason):
    monkeypatch.setattr("backend.llm_client.generate_chat_intent", lambda payload: Intent(action=action, target=target))
    agent = world.agents["herta"]
    world.teleport_player(*agent.pos)
    reply = world.chat(agent.id, message)
    assert reply["action"] == "none" and reply["inspector_debug"]["blocked_action"]["reason"] == reason
    assert "detector_device" in agent.inventory and not world.player.inventory
    assert not world.companion and not agent.move_goal


def test_unwilling_guide_can_decline_even_when_model_accepts(world, monkeypatch):
    world.agents["pompom"].affinity = 0
    monkeypatch.setattr("backend.llm_client.generate_chat_intent",
                        lambda payload: Intent(action="follow_player", target="player"))
    reply = world.chat("pompom", "陪我走走")
    assert not reply["inspector_debug"]["decision_gate"]["allow_privileged_actions"]
    assert reply["inspector_debug"]["blocked_action"]["reason"] == "privileged_action_not_authorized"
    assert not world.companion


def test_solo_move_to_survives_reload_without_turning_into_a_joint_trip(world, monkeypatch):
    monkeypatch.setattr("backend.llm_client.generate_chat_intent",
                        lambda payload: Intent(action="move_to", target="bench"))
    assert world.chat("pompom", "你打算去哪里？")["action"] == "move_to"
    world.end_chat()
    world.step(3)
    restored = resume(world)
    agent = restored.agents["pompom"]
    assert agent.move_goal == "bench" and restored.companion is None
    advance_until(restored, lambda: not agent.move_goal)
    assert distance(agent.pos, restored.map.approach_world("bench")) <= 1.5
    assert restored.player.pos == world.player.pos and not walks(restored)
    assert len(restored.client.ledger.calls) == 1


def test_route_to_a_blocked_goal_ends_at_the_reachable_cell(world):
    town = world.map
    blocked = town.landmark_center("workshop")
    cell = town.world_to_grid(*blocked)
    assert not town.walkable(*cell)
    path = path_world(town, world.player.pos, blocked)
    assert path and path[-1] == town.grid_to_world(*town.nearest_walkable(*cell))
    assert all(town.walkable(*town.world_to_grid(*point)) for point in path)


def test_speaking_about_something_else_on_day_two_does_not_erase_a_pending_promise(world):
    world.chat("pompom", "下次见面你记得问问：我能不能按时喝到合适的茶。")
    world.end_chat()
    world.minute = 1439
    world.step()
    different_topic = world.chat("pompom", "我是谁？")
    assert not different_topic["inspector_debug"]["followup_prompted"]
    greeting = world.chat("pompom", "早上好。")
    assert greeting["inspector_debug"]["followup_delivered"]
    assert "合适的茶" in greeting["speech"]
    assert not world.chat("pompom", "你好。")["inspector_debug"]["followup_prompted"]
