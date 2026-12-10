"""SQLite named saves and request_id idempotency (same request twice must not pay twice)."""
import pytest

from backend.persistence import SaveStore
from backend.world_engine import WorldEngine


def walk_to(world: WorldEngine, landmark_id: str, limit: int = 800) -> None:
    world.navigate_player(landmark_id=landmark_id)
    for _ in range(limit):
        if not world.player.path:
            return
        world.step()


def test_save_and_reload_restores_coins_items_memories_and_quests(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.persistence.SAVE_DIR", tmp_path)
    world = WorldEngine(seed=42, enable_encounters=False)
    world.quests.accept("Q1_find_watch")
    world.chat("zhongli", "刚刚带东西离开的人去了哪里？", enforce_range=False)
    world.chat("nicole", "你捡到的那枚虚数怀表能还给我吗？", enforce_range=False)
    world.step(30)

    store = SaveStore("unit-test")
    store.save(world.to_dict())
    store.close()

    revived = WorldEngine(seed=42, enable_encounters=False)
    reopened = SaveStore("unit-test")
    revived.load_dict(reopened.load())
    reopened.close()

    assert revived.player.coins == world.player.coins
    assert revived.player.inventory == world.player.inventory
    assert revived.tick == world.tick and revived.day == world.day
    assert revived.quests.summary() == world.quests.summary()
    assert len(revived.memories["zhongli"].items) == len(world.memories["zhongli"].items)
    assert revived.memories["zhongli"].scratchpad.to_dict() == world.memories["zhongli"].scratchpad.to_dict()


def test_in_memory_session_leaves_no_file(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.persistence.SAVE_DIR", tmp_path)
    store = SaveStore(None)
    store.save({"tick": 1})
    assert store.load() == {"tick": 1}
    assert not list(tmp_path.glob("*.sqlite3"))
    store.close()


def test_repeating_a_purchase_request_id_does_not_charge_twice():
    world = WorldEngine(seed=42, enable_encounters=False)
    walk_to(world, "shop")
    first = world.buy("tea_snack", request_id="req-1")
    coins_after_first = world.player.coins
    second = world.buy("tea_snack", request_id="req-1")
    assert first == second
    assert world.player.coins == coins_after_first
    assert world.player.inventory.count("tea_snack") == 1


def test_same_request_id_with_different_parameters_is_a_conflict():
    world = WorldEngine(seed=42, enable_encounters=False)
    walk_to(world, "shop")
    world.buy("tea_snack", request_id="req-2")
    conflict = world.buy("iced_americano", request_id="req-2")
    assert conflict["error"] == "request_id_conflict"
    assert conflict["status_code"] == 409


def test_repeating_a_quest_accept_is_harmless():
    world = WorldEngine(seed=42, enable_encounters=False)
    first = world.quests.accept("S1_facility_guide", request_id="q-1")
    second = world.quests.accept("S1_facility_guide", request_id="q-1")
    assert first == second


def test_chapters_must_be_taken_in_order():
    world = WorldEngine(seed=42, enable_encounters=False)
    blocked = world.quests.accept("Q3_persuade_herta")
    assert blocked["error"] == "previous_chapter_unfinished"
    assert blocked["blocking"] == "Q1_find_watch"


@pytest.mark.parametrize("slot", ["alpha", "beta"])
def test_named_slots_are_isolated(tmp_path, monkeypatch, slot):
    monkeypatch.setattr("backend.persistence.SAVE_DIR", tmp_path)
    store = SaveStore(slot)
    store.save({"slot": slot})
    store.close()
    assert (tmp_path / f"town-{slot}.sqlite3").exists()
    reopened = SaveStore(slot)
    assert reopened.load() == {"slot": slot}
    reopened.close()
