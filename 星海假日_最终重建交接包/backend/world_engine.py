"""Authoritative world simulation.

Everything high-frequency is deterministic Python with zero tokens: A* walking, the daily
schedule, energy and resting, the 8 m witness scan, encounter scheduling, money and inventory.
The model is only woken for social turns, and whatever it returns passes through the sandbox in
agent_brain before it can touch world state.
"""
from __future__ import annotations

import math
import random
from concurrent.futures import Executor, Future
from dataclasses import asdict, dataclass, field

from .agent_brain import AgentBrain, ChatContext, ChatResult
from .companion import Companion
from .conditions import Condition, get_condition
from .config import (
    ENCOUNTER_PAIR_COOLDOWN_TICKS,
    ENCOUNTER_RANGE,
    INTERACT_RANGE,
    ITEM_LABELS,
    MINUTES_PER_TICK,
    NPC_SPEED,
    REST_ENERGY_THRESHOLD,
    SHOP_STOCK,
    START_COINS,
    TICK_SECONDS,
    WITNESS_RANGE,
    WITNESS_SCAN_EVERY,
    DAY_START_HOUR,
)
from .geometry import distance, heading_to, load_map
from .llm_client import LLMClient
from .lore import select_chapter
from .budget import BudgetExceeded
from .memory_store import PUBLIC, MemoryItem, MemoryStore
from .navigation import path_world
from .prompts import PromptPayload
from .quests import QuestDirector
from .roundtable import Participant, Roundtable, plan_details
from . import world_data

BUBBLE_MIN_TICKS = 19          # 3.8 s
BUBBLE_MAX_TICKS = 60          # 12 s
SIGHTING_REPEAT_TICKS = 900    # 15 game-hours between identical routine sightings


@dataclass
class Agent:
    id: str
    name: str
    color: str
    world_tag: str
    tier: str
    title: str
    x: float
    z: float
    rot_y: float = 0.0
    state: str = "IDLE"
    anim: str = "idle"
    energy: float = 100.0
    affinity: float = 20.0
    inventory: list[str] = field(default_factory=list)
    path: list[tuple[float, float]] = field(default_factory=list)
    target_landmark: str | None = None
    home_landmark: str = "agency"
    bubble_text: str = ""
    bubble_until: int = 0
    bubble_queue: list[tuple[str, int]] = field(default_factory=list)
    point_target: dict | None = None
    session_epoch: int = 0
    talking_to_player: bool = False
    schedule_frozen_until: int = 0
    move_goal: str = ""
    pair_cooldowns: dict[str, int] = field(default_factory=dict)
    sighting_log: dict[str, int] = field(default_factory=dict)
    repeat_nag: int = 0
    last_request_signature: str = ""
    gifts_received: dict[str, int] = field(default_factory=dict)

    @property
    def pos(self) -> tuple[float, float]:
        return (self.x, self.z)


@dataclass
class Encounter:
    speaker: Agent
    listener: Agent
    topic: MemoryItem | None
    epochs: tuple[int, int]
    bubble_from: int
    line: str = ""
    reply_from: int = 0
    finish_at: int = 0


@dataclass
class Player:
    x: float
    z: float
    rot_y: float = 0.0
    coins: int = START_COINS
    inventory: list[str] = field(default_factory=list)
    reputation: int = 0
    side_quest_coins_earned: int = 0
    path: list[tuple[float, float]] = field(default_factory=list)
    navigation_target: str | None = None
    moving: bool = False
    move_input: tuple[float, float] = (0.0, 0.0)
    sprinting: bool = False

    @property
    def pos(self) -> tuple[float, float]:
        return (self.x, self.z)


class WorldEngine:
    def __init__(
        self,
        *,
        seed: int = 42,
        condition: Condition | str = "Ours",
        client: LLMClient | None = None,
        enable_encounters: bool = True,
        start_day: int = 1,
        start_hour: int = DAY_START_HOUR,
    ) -> None:
        self.map = load_map()
        self.seed = seed
        self.rng = random.Random(seed)
        self.condition = get_condition(condition) if isinstance(condition, str) else condition
        self.client = client or LLMClient()
        self.client.condition = self.condition.name
        self.brain = AgentBrain(self.client, self.condition)
        self.enable_encounters = enable_encounters
        self.tick = 0
        self.minute = start_hour * 60
        self.day = start_day
        self.time_speed = 1.0
        self.paused_by_chat = False
        self.dialogue_target: str | None = None
        self.events: list[dict] = []
        self.starbook: list[dict] = []
        self.live_dispatches: list[dict] = []
        self.unlocked_clues: list[str] = []
        self.encounter: Encounter | None = None
        self.encounter_executor: Executor | None = None
        self.encounter_generation: Future | None = None
        self.gossip_told: set[tuple[str, str, str]] = set()
        self.encounter_log: list[dict] = []
        self.request_receipts: dict[str, dict] = {}
        self.roundtable_result = None
        self.last_roundtable = None

        spawn_world = self.map.grid_to_world(*self.map.spawn)
        # Face the agency (north) on spawn so the first frame looks at the town, not the sea.
        self.player = Player(x=spawn_world[0], z=spawn_world[1], rot_y=math.pi)
        self.agents: dict[str, Agent] = {}
        self.companion: Companion | None = None
        self.memories: dict[str, MemoryStore] = {}
        self._build_agents()
        self.quests = QuestDirector(self)
        self._seed_memories()

    # ------------------------------------------------------------------ setup
    def _build_agents(self) -> None:
        for agent_id, card in world_data.characters().items():
            landmark_id = self._scheduled_landmark(card, self.hour)
            base = self.map.landmark_center(landmark_id)
            jitter = (self.rng.uniform(-1.5, 1.5), self.rng.uniform(2.0, 3.4))
            agent = Agent(
                id=agent_id,
                name=card["name"],
                color=card["color"],
                world_tag=card["world_tag"],
                tier=card["tier"],
                title=card["title"],
                x=base[0] + jitter[0],
                z=base[1] + jitter[1],
                home_landmark=landmark_id,
                affinity=float(card["utility_config"].get("initial_affinity_player", 20)),
            )
            agent.target_landmark = landmark_id
            self.agents[agent_id] = agent
            self.memories[agent_id] = MemoryStore(agent_id, card["world_tag"])
        self.agents["nicole"].inventory.append("imaginary_watch")
        self.agents["herta"].inventory.append("detector_device")
        self.agents["bangboo"].state = "SHOPKEEPER"

    def _seed_memories(self) -> None:
        stamp = self.game_time_label()
        for agent_id, card in world_data.characters().items():
            store = self.memories[agent_id]
            persona = card["persona_core"]
            for text in persona.get("day0_seeds", []):
                store.add(text, "SEED", 0, stamp, seen_by=[agent_id])
            for index, text in enumerate(persona.get("lore_memories", [])):
                store.add(text, "LORE", 0, stamp, world_tag=card["world_tag"], seen_by=[agent_id],
                          strength=2.0, topic_tags=[f"lore{index}"])
        # Q1 ground truth: Nicole picked the watch up in front of Zhongli this morning.
        watch_line_witness = (
            f"今天上午我在{self.map.landmark_label('workshop')}附近，"
            f"亲眼看见妮可拾起一枚虚数怀表，随后往{self.map.landmark_label('shop')}方向去了。")
        self.memories["zhongli"].add(watch_line_witness, "WITNESS", 0, stamp, seen_by=["zhongli"], strength=2.5,
                                    event_id="watch-picked-up", event_day=self.day, event_location="workshop")
        self.memories["nicole"].add(
            f"今天上午我在{self.map.landmark_label('workshop')}门口捡到一枚虚数怀表，"
            f"先收在{self.map.landmark_label('shop')}的柜台里等失主。",
            "WITNESS", 0, stamp, seen_by=["nicole"], strength=2.5,
            event_id="watch-picked-up", event_day=self.day, event_location="workshop")
        self.memories["herta"].add(
            f"我的虚数测绘怀表今早遗失在{self.map.landmark_label('workshop')}门口。",
            "SEED", 0, stamp, seen_by=["herta"], strength=2.0)
        # Q3 information route: the fountain stone is Zhongli's geology clue.
        self.memories["zhongli"].add(
            f"{self.map.landmark_label('fountain')}的石砖取自古海蚀层，青灰星砂的纹路能看出当年水势。",
            "WITNESS", 0, stamp, seen_by=["zhongli"], strength=2.0, topic_tags=["geology"])
        self._seed_town_incidents()
        self.starbook.append({
            "id": "sb_open", "author": "pompom", "author_name": "帕姆", "time": self.clock_label(),
            "location": "agency", "location_label": self.map.landmark_label("agency"),
            "text": "海风正好，今日的委托已经挂上公告栏啦！"})

    def _seed_town_incidents(self) -> None:
        for incident in world_data.town_incidents():
            for actor in incident["witness_agents"]:
                self.memories[actor].add(
                    incident["memory_text"], "WITNESS", self.tick, self.game_time_label(),
                    seen_by=[actor], event_id=incident["incident_id"], event_day=self.day,
                    event_location=incident["menu_override"]["target_spot_id"])

    # ------------------------------------------------------------------ time
    @property
    def hour(self) -> int:
        return int(self.minute // 60) % 24

    @property
    def minute_of_hour(self) -> int:
        return int(self.minute) % 60

    def clock_label(self) -> str:
        return f"{self.hour:02d}:{self.minute_of_hour:02d}"

    def game_time_label(self) -> str:
        return f"Day {self.day} {self.clock_label()}"

    def _schedule_slot(self, card: dict, hour: int) -> dict:
        for slot in card["daily_schedule"]:
            if slot["start_hour"] <= hour < slot["end_hour"]:
                return slot
        return card["daily_schedule"][0]

    def _scheduled_landmark(self, card: dict, hour: int) -> str:
        return self._schedule_slot(card, hour)["landmark"]

    # ------------------------------------------------------------------ tick
    def step(self, steps: int = 1) -> None:
        for _ in range(steps):
            self._tick_once()

    def _tick_once(self) -> None:
        self.tick += 1
        if not self.paused_by_chat:
            self.minute += MINUTES_PER_TICK * self.time_speed
            if self.minute >= 1440:
                self.minute -= 1440
                self.day += 1
                self._on_new_day()
        self._advance_encounter()
        for agent in self.agents.values():
            self._update_agent(agent)
        self._update_player()
        if self.tick % WITNESS_SCAN_EVERY == 0:
            self._witness_scan()
        if self.enable_encounters and self.tick % 15 == 0:
            self._maybe_encounter()
        self.quests.on_tick()

    def _on_new_day(self) -> None:
        self._seed_town_incidents()
        self.log_event(f"Day {self.day} 的海风吹起来了。")
        for store in self.memories.values():
            store.scratchpad.pending_followup = bool(store.scratchpad.open_loop)

    def _update_agent(self, agent: Agent) -> None:
        if agent.bubble_until and self.tick >= agent.bubble_until:
            agent.bubble_text = ""
            agent.bubble_until = 0
        if not agent.bubble_text and agent.bubble_queue:
            text, ticks = agent.bubble_queue.pop(0)
            agent.bubble_text = text
            agent.bubble_until = self.tick + ticks
        if agent.point_target and self.tick >= agent.point_target.get("expires", 0):
            agent.point_target = None
        if agent.id == "bangboo":
            agent.anim = "idle"
            return
        if agent.talking_to_player:
            agent.state = "TALKING"
            agent.anim = "talk"
            agent.path = []
            return
        if self.encounter and agent.id in (self.encounter.speaker.id, self.encounter.listener.id):
            agent.anim = "talk" if agent.bubble_text else "idle"
            return
        if self.companion and self.companion.agent_id == agent.id:
            self._update_companion(agent, self.companion)
            return
        if agent.move_goal:
            destination = agent.move_goal
            goal = (self.map.approach_world(destination) if destination in self.map.landmarks
                    else self.agents[destination].pos)
            if distance(agent.pos, goal) > 1.5:
                self._walk_towards(agent, goal)
                return
            agent.path.clear()
            agent.move_goal = ""
            agent.state, agent.anim = "IDLE", "idle"
            agent.target_landmark = None
            return

        agent.energy = max(0.0, agent.energy - 0.02)
        if agent.state == "RESTING":
            agent.energy = min(100.0, agent.energy + 0.25)
            agent.anim = "sit"
            if agent.energy >= 60:
                agent.state = "IDLE"
                agent.target_landmark = None
            return
        if agent.energy < REST_ENERGY_THRESHOLD and agent.target_landmark != "bench":
            agent.target_landmark = "bench"
            self._set_path(agent, self.map.approach_world("bench"))

        card = world_data.characters()[agent.id]
        scheduled = self._scheduled_landmark(card, self.hour)
        if self.tick >= agent.schedule_frozen_until and agent.target_landmark not in {scheduled, "bench"}:
            if not agent.path:
                agent.target_landmark = scheduled
                self._set_path(agent, self._wander_point(scheduled))

        if agent.path:
            self._advance_path(agent)
        else:
            agent.state = "IDLE"
            agent.anim = "idle"
            if agent.target_landmark == "bench" and agent.energy < REST_ENERGY_THRESHOLD:
                agent.state = "RESTING"
            elif self.rng.random() < 0.02:
                self._set_path(agent, self._wander_point(agent.target_landmark or scheduled))

    def _wander_point(self, landmark_id: str) -> tuple[float, float]:
        base = self.map.landmark_center(landmark_id)
        for _ in range(8):
            candidate = (base[0] + self.rng.uniform(-6, 6), base[1] + self.rng.uniform(1.5, 6.5))
            gx, gz = self.map.world_to_grid(*candidate)
            if self.map.walkable(gx, gz):
                return self.map.grid_to_world(gx, gz)
        return self.map.approach_world(landmark_id)

    def end_companion(self, agent_id: str) -> dict:
        if not self.companion or self.companion.agent_id != agent_id:
            return {"ok": False, "error": "同行已结束或已切换。"}
        agent = self.agents[agent_id]
        self.companion = None
        agent.path.clear()
        agent.target_landmark = None
        if not agent.talking_to_player:
            agent.state, agent.anim = "IDLE", "idle"
        self.log_event(f"{agent.name}结束同行，回到自己的行程。")
        return {"ok": True}

    def _update_companion(self, agent: Agent, trip: Companion) -> None:
        if self.paused_by_chat or self.dialogue_target:
            agent.state, agent.anim = "WAITING", "idle"
            return
        goal = self.map.approach_world(trip.destination) if trip.destination else self.player.pos
        step = trip.next_step(distance(agent.pos, self.player.pos), distance(agent.pos, goal) <= 0.3,
                              distance(self.player.pos, goal))
        if step in {"follow", "guide"}:
            self._walk_towards(agent, goal, stop_at=2.0 if step == "follow" else 0.3)
            agent.state = "FOLLOW" if step == "follow" else "GUIDING"
        elif step == "wait":
            agent.state, agent.anim = "WAITING", "idle"
            agent.rot_y = heading_to(agent.pos, self.player.pos)
        else:
            self.end_companion(agent.id)
            if step == "arrived":
                name = self.map.landmark_name(trip.destination)
                self.memories[agent.id].add(
                    f"我和联络官一起走到了{name}。", "WITNESS", self.tick, self.game_time_label(),
                    seen_by=[agent.id], private_with_player=True, topic_tags=["shared_walk"],
                    event_location=trip.destination)
                agent.bubble_text = f"到了，这里就是{name}。"
                agent.bubble_until = self.tick + BUBBLE_MIN_TICKS
                self.log_event(f"你和{agent.name}一起抵达了{name}。")

    def _set_path(self, agent: Agent, goal: tuple[float, float]) -> None:
        agent.path = path_world(self.map, agent.pos, goal)

    def _advance_path(self, agent: Agent) -> None:
        step = NPC_SPEED * TICK_SECONDS
        agent.state = "WALKING"
        agent.anim = "walk"
        while step > 0 and agent.path:
            target = agent.path[0]
            gap = distance(agent.pos, target)
            if gap <= step:
                agent.x, agent.z = target
                agent.path.pop(0)
                step -= gap
            else:
                ratio = step / gap
                agent.x += (target[0] - agent.x) * ratio
                agent.z += (target[1] - agent.z) * ratio
                agent.rot_y = heading_to((agent.x, agent.z), target)
                step = 0
        if not agent.path:
            agent.state = "IDLE"
            agent.anim = "idle"

    def _walk_towards(self, agent: Agent, goal: tuple[float, float], stop_at: float = 1.5) -> None:
        if distance(agent.pos, goal) <= stop_at:
            agent.anim = "idle"
            return
        if not agent.path or distance(agent.path[-1], goal) > 2.0:
            self._set_path(agent, goal)
        self._advance_path(agent)

    def set_move_input(self, dx: float, dz: float, sprint: bool = False) -> None:
        """Latched WASD vector; the tick loop applies it so the client posts only on key changes."""
        self.player.move_input = (dx, dz)
        self.player.sprinting = sprint
        if dx or dz:
            self.player.path = []

    def _update_player(self) -> None:
        dx, dz = self.player.move_input
        if dx or dz:
            self.move_player(dx, dz, self.player.sprinting)
            self.player.moving = True
            return
        if not self.player.path:
            self.player.moving = False
            return
        from .config import PLAYER_SPEED

        step = PLAYER_SPEED * TICK_SECONDS
        self.player.moving = True
        while step > 0 and self.player.path:
            target = self.player.path[0]
            gap = distance(self.player.pos, target)
            if gap <= step:
                self.player.x, self.player.z = target
                self.player.path.pop(0)
                step -= gap
            else:
                ratio = step / gap
                self.player.x += (target[0] - self.player.x) * ratio
                self.player.z += (target[1] - self.player.z) * ratio
                self.player.rot_y = heading_to(self.player.pos, target)
                step = 0
        if not self.player.path:
            self.player.moving = False
            self.player.navigation_target = None

    # ------------------------------------------------------------- perception
    def _witness_scan(self) -> None:
        """8 m geometric scan. Routine sightings are deduped by (who, where) and kept weak: without
        that, hundreds of near-identical "I saw X at Y" lines crowd out the memories that matter."""
        stamp = self.game_time_label()
        for agent in self.agents.values():
            if agent.id == "bangboo":
                continue
            landmark_id = self.map.landmark_at(agent.x, agent.z, radius=6.0)
            if not landmark_id:
                continue
            for other in self.agents.values():
                if other.id == agent.id or other.id == "bangboo":
                    continue
                if distance(agent.pos, other.pos) > WITNESS_RANGE:
                    continue
                key = f"{other.id}@{landmark_id}"
                if self.tick - agent.sighting_log.get(key, -10**9) < SIGHTING_REPEAT_TICKS:
                    continue
                agent.sighting_log[key] = self.tick
                self.memories[agent.id].add(
                    f"{stamp}，我在{self.map.landmark_label(landmark_id)}看见{other.name}。",
                    "WITNESS", self.tick, stamp, seen_by=[agent.id], strength=0.6)

    def observe_player_action(self, text: str, landmark_id: str | None = None) -> None:
        stamp = self.game_time_label()
        for agent in self.agents.values():
            if agent.id == "bangboo":
                continue
            if distance(agent.pos, self.player.pos) <= WITNESS_RANGE:
                self.memories[agent.id].add(text, "WITNESS", self.tick, stamp, seen_by=[agent.id])

    # -------------------------------------------------------------- encounters
    def _maybe_encounter(self) -> None:
        if self.encounter or self.encounter_generation:
            return
        candidates = [
            a for a in self.agents.values()
            if a.id != "bangboo" and not a.talking_to_player and a.state in {"IDLE", "WALKING"} and not a.bubble_text and not a.bubble_queue
        ]
        self.rng.shuffle(candidates)
        for i, first in enumerate(candidates):
            for second in candidates[i + 1:]:
                if distance(first.pos, second.pos) > ENCOUNTER_RANGE:
                    continue
                if self.tick < first.pair_cooldowns.get(second.id, 0):
                    continue
                self._run_encounter(first, second)
                return

    def _active_news(self, item: MemoryItem) -> bool:
        if not item.event_id or item.event_day != self.day:
            return False
        return item.event_id != "watch-picked-up" or "imaginary_watch" in self.agents["nicole"].inventory

    def _topic_for(self, speaker: Agent, listener: Agent) -> tuple[int, MemoryItem | None]:
        """Rank gaps in both directions before selecting a speaker."""
        store = self.memories[speaker.id]
        heard = self.memories[listener.id].items
        known = {item.event_id for item in heard
                 if listener.id in item.seen_by and item.event_id and item.event_day == self.day}
        lore = None
        persona = world_data.characters()[speaker.id]["persona_core"]
        for item in reversed(store.items):
            if (speaker.id not in item.seen_by or listener.id in item.seen_by or item.private_with_player
                    or item.world_tag not in (PUBLIC, speaker.world_tag)
                    or (item.mem_id, speaker.id, listener.id) in self.gossip_told):
                continue
            if item.source_type == "LORE":
                index = item.topic_tags[0].removeprefix("lore") if item.topic_tags else ""
                if persona.get("lore_index", {}).get(index, {}).get("public") is True:
                    lore = item
                continue
            if item.world_tag not in (PUBLIC, listener.world_tag):
                continue
            if (item.source_type in {"WITNESS", "DISPATCH", "HEARSAY"}
                    and self._active_news(item) and item.event_id not in known):
                return 2, item
        return (1, lore) if lore else (0, None)

    def _run_encounter(self, first: Agent, second: Agent, *, stage: bool = False) -> bool:
        if (self.encounter or self.encounter_generation or first is second
                or any(a.id == "bangboo" or a.talking_to_player or a.bubble_text
                       or a.state not in {"IDLE", "WALKING"} for a in (first, second))):
            return False
        if distance(first.pos, second.pos) > ENCOUNTER_RANGE:
            if not stage:
                return False
            second.x, second.z = first.x + 1.6, first.z + 0.6
            second.path = []
        options = [(self._topic_for(a, b), a, b) for a, b in ((first, second), (second, first))]
        (_, topic), speaker, listener = max(options, key=lambda opt: opt[0][0])
        encounter = Encounter(speaker, listener, topic, (speaker.session_epoch, listener.session_epoch),
                              self.tick + 1)
        self.encounter = encounter
        cooldown = self.tick + ENCOUNTER_PAIR_COOLDOWN_TICKS
        speaker.pair_cooldowns[listener.id] = listener.pair_cooldowns[speaker.id] = cooldown
        payload = self._encounter_prompt(encounter)
        if self.encounter_executor:
            self.encounter_generation = self.encounter_executor.submit(self._encounter_line, payload, topic)
        else:
            encounter.line = self._encounter_line(payload, topic)
        return True

    def _advance_encounter(self) -> None:
        encounter = self.encounter
        if self.encounter_generation:
            if not self.encounter_generation.done():
                return
            future, self.encounter_generation = self.encounter_generation, None
            if encounter:
                encounter.line = future.result()
        if not encounter:
            return
        a, b, item = encounter.speaker, encounter.listener, encounter.topic
        if (encounter.epochs != (a.session_epoch, b.session_epoch)
                or distance(a.pos, b.pos) > ENCOUNTER_RANGE
                or item and item.event_id and not self._active_news(item)):
            self._cancel_encounter()
            return
        if self.tick < encounter.bubble_from:
            return
        if not encounter.reply_from:
            a.bubble_text = encounter.line
            a.bubble_until = self.tick + max(BUBBLE_MIN_TICKS, min(BUBBLE_MAX_TICKS, int(len(encounter.line) * 1.6)))
            encounter.reply_from = a.bubble_until
            encounter.finish_at = encounter.reply_from + BUBBLE_MIN_TICKS
            self.memories[b.id].add(
                f"{a.name}说过：「{encounter.line}」", "HEARSAY", self.tick, self.game_time_label(),
                seen_by=[b.id], strength=1.2, world_tag=item.world_tag if item and item.event_id else PUBLIC,
                event_id=item.event_id if item else "",
                event_day=item.event_day if item else 0, event_location=item.event_location if item else "")
            if item:
                self.gossip_told.add((item.mem_id, a.id, b.id))
                if item.event_location and item.event_id and item.world_tag == PUBLIC:
                    self._post_starbook(a.id, encounter.line, item.event_location)
            self.encounter_log.append({"tick": self.tick, "speaker": a.id, "listener": b.id, "text": encounter.line})
        elif self.tick == encounter.reply_from:
            b.bubble_text, b.bubble_until = "原来如此，我记下了。", encounter.finish_at
        elif self.tick >= encounter.finish_at:
            self.encounter = None

    def _cancel_encounter(self) -> None:
        if self.encounter:
            for a in (self.encounter.speaker, self.encounter.listener):
                a.bubble_text, a.bubble_until = "", 0
            self.encounter = None

    def _encounter_prompt(self, encounter: Encounter) -> PromptPayload:
        speaker, listener, item = encounter.speaker, encounter.listener, encounter.topic
        card = world_data.characters()[speaker.id]
        here = self.map.nearest_landmark(speaker.x, speaker.z)
        return PromptPayload(
            agent_id=speaker.id, agent_name=speaker.name,
            persona_style=card["persona_core"]["speaking_style"],
            style_exemplars=card["persona_core"]["style_exemplars"][:4],
            world_tag=card["world_tag"], game_time=self.game_time_label(),
            location_label=self.map.landmark_label(here),
            player_message=f"路上遇到{listener.name}。用一句话转述给出的消息，保留地点和信源；没有消息就寒暄。",
            listener=listener.id,
            memories=[{"text": item.prompt_text(), "source_type": item.source_type, "score": 1.0}] if item else [],
            allowed_actions=["none"], kind="encounter")

    def _encounter_line(self, payload: PromptPayload, item: MemoryItem | None) -> str:
        try:
            intent, _ = self.client.complete(payload, kind="encounter")
            line = intent.speech
        except BudgetExceeded:
            line = ""
        # A transmitted event id must correspond to a fact actually spoken in the bubble.
        if item and item.event_id and item.text not in line:
            return item.text
        return line or (item.text if item else "今天的海风真舒服。")

    def force_encounter(self, first_id: str, second_id: str) -> dict:
        """Stage a street-corner encounter on demand (demo + tests) through the normal path."""
        first, second = self.agents.get(first_id), self.agents.get(second_id)
        if not first or not second:
            return {"ok": False, "error": "unknown_agent"}
        if self.encounter or self.encounter_generation:
            return {"ok": False, "error": "encounter_busy"}
        if not self._run_encounter(first, second, stage=True):
            return {"ok": False, "error": "participants_unavailable"}
        staged = self.encounter
        return {"ok": True, "speaker": staged.speaker.id, "listener": staged.listener.id,
                "bubble_from": staged.bubble_from, "log": None}

    def _post_starbook(self, author_id: str, text: str, landmark_id: str | None = None) -> None:
        if not landmark_id:
            author = self.agents[author_id]
            landmark_id = self.map.landmark_at(author.x, author.z, radius=8.0) or self.map.nearest_landmark(*author.pos)
        location_label = self.map.landmark_label(landmark_id)
        if not self.map.landmark(landmark_id):
            spot = next((s for s in world_data.travel_menu()["spots"] if s["id"] == landmark_id), None)
            if spot:
                location_label = f"{spot['label']} ({landmark_id})"
        self.starbook.insert(0, {
            "id": f"sb_{self.tick}_{author_id}",
            "author": author_id,
            "author_name": self.agents[author_id].name,
            "time": self.clock_label(),
            "location": landmark_id,
            "location_label": location_label,
            "text": text,
        })
        del self.starbook[24:]

    # ---------------------------------------------------------------- dispatch
    def apply_live_dispatch(self, dispatch: dict) -> dict:
        """Move a scheduled event and write WITNESS memories for whoever was standing there."""
        stamp = self.game_time_label()
        event = world_data.scheduled_events().get(dispatch["event_id"], {})
        record = {
            "event_id": dispatch["event_id"],
            "title": event.get("title", dispatch["event_id"]),
            "old_landmark": dispatch["old_landmark"],
            "new_landmark": dispatch["new_landmark"],
            "new_time": dispatch["new_time"],
            "reason": dispatch["reason"],
            "public": False,
            "tick": self.tick,
        }
        text = (f"{event.get('title', '活动')}临时改期：{dispatch['reason']}，"
                f"现在改在{self.map.landmark_label(dispatch['new_landmark'])}，时间 {dispatch['new_time']}。")
        record["gossip_key"] = f"dispatch:{record['event_id']}:{self.tick}:{len(self.live_dispatches)}"
        for agent_id in dispatch.get("initial_witnesses", []):
            if agent_id in self.memories:
                self.memories[agent_id].add(text, "DISPATCH", self.tick, stamp, seen_by=[agent_id], strength=2.5,
                                            event_id=record["gossip_key"],
                                            event_day=self.day, event_location=dispatch["new_landmark"])
        for previous in self.live_dispatches:
            if previous["event_id"] == record["event_id"]:
                old_key = previous.get("gossip_key")
                for store in self.memories.values():
                    for item in store.items:
                        if item.event_id == old_key:
                            item.event_day = 0
        self.live_dispatches.append(record)
        self.log_event(f"{record['title']}的日程有变，可以向在场居民打听。")
        return record

    def log_event(self, text: str) -> None:
        self.events.insert(0, {"tick": self.tick, "time": self.clock_label(), "text": text})
        del self.events[20:]

    # ------------------------------------------------------------------- chat
    def nearby_agents(self, origin: tuple[float, float], radius: float = INTERACT_RANGE) -> list[Agent]:
        return [a for a in self.agents.values() if distance(a.pos, origin) <= radius]

    def begin_chat(self, agent_id: str, *, enforce_range: bool = True) -> dict:
        agent = self.agents.get(agent_id)
        if agent is None:
            return {"error": f"unknown agent {agent_id}"}
        if enforce_range and distance(agent.pos, self.player.pos) > INTERACT_RANGE + 1.5:
            return {"error": "too_far", "speech": "（距离太远了，走近些再说话。）"}

        if self.dialogue_target != agent_id or not agent.talking_to_player:
            self.end_chat()
            if self.encounter and agent_id in (self.encounter.speaker.id, self.encounter.listener.id):
                self._cancel_encounter()
            agent.session_epoch += 1
            agent.talking_to_player = True
            self.dialogue_target = agent_id
            agent.bubble_queue.clear()
            if agent_id != "bangboo":
                agent.path.clear()
                agent.state, agent.anim = "TALKING", "talk"
        agent.schedule_frozen_until = self.tick + 600
        return {"ok": True, "agent_id": agent_id, "session_epoch": agent.session_epoch}

    def chat(
        self,
        agent_id: str,
        message: str,
        *,
        offered_item_id: str | None = None,
        offer_mode: str = "show",
        enforce_range: bool = True,
        listener: str = "player",
    ) -> dict:
        if agent_id == "bangboo":
            return self._shop_chat(message, listener, offered_item_id)
        opened = self.begin_chat(agent_id, enforce_range=enforce_range)
        if not opened.get("ok"):
            return opened
        agent = self.agents[agent_id]

        signature = message.strip()[:12]
        if signature and signature == agent.last_request_signature:
            agent.repeat_nag += 1
        else:
            agent.repeat_nag = 0
        agent.last_request_signature = signature

        gift_item = offered_item_id if offer_mode == "gift" else None
        ctx = self._chat_context(agent, message, offered_item_id, listener)
        result: ChatResult = self.brain.respond(ctx, self.memories[agent_id])
        exchange = (agent_id == "herta" and result.intent.action == "hand_over_item"
                    and result.intent.target == "detector_device" and "detector_device" in agent.inventory
                    and offered_item_id in {need["item_id"] for need in
                                            world_data.characters()[agent_id]["utility_config"]["secondary_needs"]}
                    and offered_item_id in self.player.inventory and not gift_item)
        self._apply_intent(agent, result)
        if exchange:
            self.player.inventory.remove(offered_item_id)
            agent.inventory.append(offered_item_id)
            self.log_event(f"联络官用{ITEM_LABELS.get(offered_item_id, offered_item_id)}换到了探测仪。")

        stamp = self.game_time_label()
        store = self.memories[agent_id]
        if not result.usage.get("degraded"):
            store.remember_exchange(message, result.intent.speech)
        store.add(f"联络官说：{message}", "PLAYER_CHAT", self.tick, stamp, seen_by=[agent_id])

        if gift_item:
            self._give_gift(agent, gift_item)

        self.quests.on_chat(agent, message, result)
        response = {
            "agent_id": agent_id,
            "name": agent.name,
            "speech": result.intent.speech,
            "emotion": result.intent.emotion,
            "action": result.intent.action,
            "target": result.intent.target,
            "inspector_debug": result.inspector,
        }
        bubble_ticks = max(BUBBLE_MIN_TICKS, min(BUBBLE_MAX_TICKS, int(len(result.intent.speech) * 1.6)))
        agent.bubble_text = result.intent.speech[:60]
        agent.bubble_until = self.tick + bubble_ticks
        return response

    def _chat_context(self, agent: Agent, message: str, offered_item_id: str | None, listener: str) -> ChatContext:
        landmark_id = self.map.landmark_at(agent.x, agent.z, radius=6.0) or self.map.nearest_landmark(agent.x, agent.z)
        known = [a.id for a in self.agents.values() if a.id != agent.id]
        bystanders = any(
            other.id not in {agent.id, "bangboo"} and distance(other.pos, agent.pos) <= 4.0
            for other in self.agents.values())
        guarantor = max(
            (self.agents[a].affinity for a in known if a != "bangboo"
             and distance(self.agents[a].pos, agent.pos) <= 4.0), default=0.0)
        quest_state = self.quests.chat_modifiers(agent.id, message)
        schedule = self._schedule_slot(world_data.characters()[agent.id], self.hour)
        ctx = ChatContext(
            agent_id=agent.id,
            listener=listener,
            player_message=message,
            game_time=self.game_time_label(),
            day=self.day,
            tick=self.tick,
            location_label=self.map.landmark_label(landmark_id),
            scheduled_activity=schedule["activity"] if schedule["landmark"] == landmark_id else "",
            player_inventory=list(self.player.inventory),
            offered_item_id=offered_item_id,
            agent_inventory=list(agent.inventory),
            affinity=agent.affinity,
            energy=agent.energy,
            has_bystanders=bystanders,
            guarantor_affinity=guarantor,
            repeat_nag_count=agent.repeat_nag,
            prior_gifts_same_item=agent.gifts_received.get(offered_item_id or "", 0),
            unlocked_clues=list(self.unlocked_clues),
            known_agents=known,
            quest_hint=quest_state.get("hint", ""),
        )
        ctx.quest_urgency = quest_state.get("urgency", 0.0)          # type: ignore[attr-defined]
        ctx.quest_authorized = quest_state.get("authorized", False)  # type: ignore[attr-defined]
        return ctx

    def _apply_intent(self, agent: Agent, result: ChatResult) -> None:
        intent = result.intent
        if intent.action == "point_at" and intent.target:
            if intent.target in self.map.landmarks:
                target_pos = self.map.landmark_center(intent.target)
            elif intent.target in self.agents:
                target_pos = self.agents[intent.target].pos
            else:
                return
            agent.rot_y = heading_to(agent.pos, target_pos)
            agent.point_target = {"x": target_pos[0], "z": target_pos[1], "expires": self.tick + 60,
                                  "target_id": intent.target}
            agent.anim = "point"
        elif intent.action == "hand_over_item" and intent.target in agent.inventory:
            agent.inventory.remove(intent.target)
            self.player.inventory.append(intent.target)
            agent.affinity = min(100.0, agent.affinity + 5)
            self.log_event(f"{agent.name}把{ITEM_LABELS.get(intent.target, intent.target)}交给了联络官。")
        elif intent.action == "follow_player":
            if self.companion:
                self.end_companion(self.companion.agent_id)
            destination = intent.target if intent.target in self.map.landmarks else ""
            self.companion = Companion(agent.id, destination)
            agent.path.clear()
            agent.move_goal = ""
            self.log_event(f"{agent.name}准备与你同行，结束对话后出发。")
        elif intent.action == "move_to" and (intent.target in self.map.landmarks or intent.target in self.agents):
            if not self.companion or self.companion.agent_id != agent.id:
                agent.path.clear()
                agent.move_goal = intent.target
        elif intent.action == "post_starbook":
            self._post_starbook(agent.id, intent.starbook_text or intent.speech)

    def _give_gift(self, agent: Agent, item_id: str) -> None:
        if item_id not in self.player.inventory:
            return
        self.player.inventory.remove(item_id)
        agent.inventory.append(item_id)
        agent.gifts_received[item_id] = agent.gifts_received.get(item_id, 0) + 1
        bonus = 15 if agent.gifts_received[item_id] == 1 else 5
        agent.affinity = min(100.0, agent.affinity + bonus)
        self.log_event(f"联络官把{ITEM_LABELS.get(item_id, item_id)}送给了{agent.name}。")

    def end_chat(self, agent_id: str | None = None) -> dict:
        target = agent_id or self.dialogue_target
        if target and target == self.dialogue_target:
            agent = self.agents[target]
            agent.talking_to_player = False
            agent.schedule_frozen_until = 0
            if agent.state == "TALKING":
                agent.state, agent.anim = "IDLE", "idle"
            self.dialogue_target = None
        return {"ok": True}

    def _shop_chat(self, message: str, listener: str, offered_item_id: str | None) -> dict:
        store = self.memories["bangboo"]
        debug = {"retrieved_memories": [], "blocked_memories": []}
        names = {"tea_snack": ("茶点", "茶", "点心"), "iced_americano": ("冰美式", "美式", "咖啡")}
        requested = [item for item, aliases in names.items() if any(name in message for name in aliases)]
        shopping = requested or offered_item_id or any(word in message for word in ("营业", "多少钱", "价格", "买", "卖什么", "菜单"))
        if shopping:
            stock = requested or list(SHOP_STOCK)
            prices = "，".join(f"{SHOP_STOCK[item]['label']} {SHOP_STOCK[item]['price']} 币" for item in stock)
            speech = f"嗯呢！（{prices}。）"
        elif any(word in message for word in ("叫什么", "你是谁")):
            speech = "嗯呢！（我是招财邦布，今天也在看店。）"
        elif any(word in message for word in ("你好", "在吗", "早上好")):
            speech = "嗯呢！（你好呀，欢迎光临。）"
        else:
            speech = "嗯呢？（可以再说清楚一点吗？）"
        if listener == "player":
            lore = None
            if self.condition.enable_state_rag and not shopping:
                lore = select_chapter(world_data.characters()["bangboo"], message, store.story_cursor)
            if lore:
                result = store.retrieve(message, self.tick, listener=listener, top_k=1, lore=lore)
                lore = result.lore
                debug = result.inspector()
                if lore:
                    speech = lore.scripted_reply(message, result.memories[0].item.text)
            store.story_cursor = lore.chapter if lore else None
            store.remember_exchange(message, speech)
        return {"agent_id": "bangboo", "name": "招财邦布", "speech": speech,
                "emotion": "neutral", "action": "none", "target": "",
                "inspector_debug": {"mode": "scripted_L1", **debug,
                                    "scratchpad": {}, "decision_gate": {"version": "scripted"},
                                    "latency_ms": 0, "tokens_used": 0, "status": "ok"}}

    # ------------------------------------------------------------------- shop
    def buy(self, item_id: str, request_id: str | None = None) -> dict:
        receipt = self._receipt(request_id, {"item_id": item_id})
        if receipt is not None:
            return receipt
        if item_id not in SHOP_STOCK:
            return self._store_receipt(request_id, {"ok": False, "error": "no_such_item"})
        if distance(self.player.pos, self.map.landmark_center("shop")) > 6.0:
            return self._store_receipt(request_id, {"ok": False, "error": "too_far_from_shop"})
        price = SHOP_STOCK[item_id]["price"]
        if self.player.coins < price:
            return self._store_receipt(request_id, {"ok": False, "error": "not_enough_coins"})
        self.player.coins -= price
        self.player.inventory.append(item_id)
        self.log_event(f"联络官在{self.map.landmark_label('shop')}买下了{SHOP_STOCK[item_id]['label']}（{price} 币）。")
        self.observe_player_action(
            f"联络官在{self.map.landmark_label('shop')}买了{SHOP_STOCK[item_id]['label']}。")
        return self._store_receipt(request_id, {"ok": True, "item_id": item_id, "coins": self.player.coins,
                                                "inventory": list(self.player.inventory)})

    # -------------------------------------------------------------- movement
    def move_player(self, dx: float, dz: float, sprint: bool = False) -> dict:
        from .config import PLAYER_SPEED, PLAYER_SPRINT_SPEED

        speed = PLAYER_SPRINT_SPEED if sprint else PLAYER_SPEED
        length = math.hypot(dx, dz)
        if length > 0:
            dx, dz = dx / length, dz / length
        step = speed * TICK_SECONDS
        nx, nz = self.player.x + dx * step, self.player.z + dz * step
        gx, gz = self.map.world_to_grid(nx, nz)
        if self.map.walkable(gx, gz):
            self.player.x, self.player.z = nx, nz
        elif self.map.walkable(*self.map.world_to_grid(nx, self.player.z)):
            self.player.x = nx          # slide along the wall instead of sticking to it
        elif self.map.walkable(*self.map.world_to_grid(self.player.x, nz)):
            self.player.z = nz
        if length > 0:
            self.player.rot_y = heading_to((0, 0), (dx, dz))
        return {"x": self.player.x, "z": self.player.z}

    def navigate_player(self, *, landmark_id: str | None = None, agent_id: str | None = None,
                        x: float | None = None, z: float | None = None) -> dict:
        if landmark_id:
            goal = self.map.approach_world(landmark_id)
            self.player.navigation_target = landmark_id
        elif agent_id and agent_id in self.agents:
            goal = self.agents[agent_id].pos
            self.player.navigation_target = agent_id
        elif x is not None and z is not None:
            goal = (x, z)
            self.player.navigation_target = None
        else:
            return {"ok": False, "error": "no_target"}
        self.player.path = path_world(self.map, self.player.pos, goal)
        return {"ok": True, "steps": len(self.player.path)}

    def teleport_player(self, x: float, z: float) -> None:
        self.player.x, self.player.z = x, z
        self.player.path = []

    # ------------------------------------------------------------- roundtable
    def run_roundtable(self, topic_id: str = "weekend_trip_01", *, moderator_mode: str = "policy",
                       participants: list[str] | None = None, request_id: str | None = None) -> dict:
        participant_ids = ["zhongli", "herta", "aventurine", "nicole"] if participants is None else participants
        params = {"topic_id": topic_id, "mode": moderator_mode, "participants": list(participant_ids)}
        receipt = self._receipt(request_id, params)
        if receipt is not None:
            return receipt
        eligible = set(world_data.characters()) - {"pompom", "bangboo"}
        if (len(participant_ids) != 4 or len(set(participant_ids)) != 4
                or not set(participant_ids) <= eligible or moderator_mode not in {"none", "rule", "policy"}):
            return {"ok": False, "error": "invalid_roundtable_configuration", "status_code": 422}
        incident = None
        truth_incident = None
        if topic_id == "weekend_trip_dynamic":
            incident = world_data.town_incidents()[0]
            truth_incident = incident["menu_override"]
        table_participants = []
        for agent_id in participant_ids:
            card = world_data.characters()[agent_id]
            incident_text = ""
            override = None
            if incident:
                knowledge = next((item for item in reversed(self.memories[agent_id].items)
                                  if item.event_id == incident["incident_id"] and item.event_day == self.day
                                  and item.source_type in {"WITNESS", "HEARSAY"}
                                  and item.world_tag in (PUBLIC, card["world_tag"])
                                  and agent_id in item.seen_by and not item.private_with_player), None)
                if knowledge:
                    incident_text = knowledge.prompt_text()
                    override = incident["menu_override"]
            table_participants.append(Participant(
                agent_id=agent_id, name=card["name"],
                constraints=card["utility_config"].get("travel_constraints", {}),
                incident_text=incident_text, incident_override=override,
                store=self.memories[agent_id]))
        engine = Roundtable(self.client, self.condition)
        result = engine.run(
            topic_id=topic_id, topic="周末的海风圆桌", participants=table_participants,
            moderator_mode=moderator_mode, player_suggestion="大家挑一个所有人都能接受的方案。",
            initial_proposal=("bonfire_terrace", "tier2_190", "tea_and_photo"),
            truth_incident=truth_incident)
        self.last_roundtable = result
        self.quests.on_roundtable(result)
        payload = {
            "topic_id": result.topic_id,
            "moderator_mode": result.moderator_mode,
            "blackboard_history": result.blackboard_history,
            "turns": result.turns,
            "final_plan": result.final_plan,
            "votes": result.votes,
            "metrics": result.metrics,
        }
        return self.remember_request(request_id, params, payload)

    # -------------------------------------------------------------- receipts
    def _receipt(self, request_id: str | None, params: dict) -> dict | None:
        if not request_id:
            return None
        stored = self.request_receipts.get(request_id)
        if stored is None:
            return None
        if stored["params"] != params:
            return {"ok": False, "error": "request_id_conflict", "status_code": 409}
        return stored["response"]

    def _store_receipt(self, request_id: str | None, response: dict) -> dict:
        if request_id:
            params = {k: v for k, v in response.items() if k in {"item_id", "topic_id", "mode", "quest_id"}}
            self.request_receipts[request_id] = {"params": params, "response": response}
        return response

    def remember_request(self, request_id: str | None, params: dict, response: dict) -> dict:
        if request_id:
            self.request_receipts[request_id] = {"params": params, "response": response}
        return response

    def lookup_request(self, request_id: str | None, params: dict) -> dict | None:
        return self._receipt(request_id, params)

    # ---------------------------------------------------------------- snapshot
    def snapshot(self) -> dict:
        return {
            "type": "world_tick",
            "companion": asdict(self.companion) if self.companion else None,
            "tick": self.tick,
            "seed": self.seed,
            "condition": self.condition.name,
            "game_time": {"day": self.day, "hour": self.hour, "minute": self.minute_of_hour,
                          "paused_by_chat": self.paused_by_chat, "label": self.game_time_label()},
            "player": {
                "x": round(self.player.x, 3), "z": round(self.player.z, 3), "rot_y": round(self.player.rot_y, 3),
                "coins": self.player.coins, "inventory": list(self.player.inventory),
                "inventory_labels": [ITEM_LABELS.get(i, i) for i in self.player.inventory],
                "reputation": self.player.reputation,
                "side_quest_coins_earned": self.player.side_quest_coins_earned,
                "moving": self.player.moving, "navigation_target": self.player.navigation_target,
                "sprinting": self.player.sprinting and any(self.player.move_input) and self.player.moving,
            },
            "agents": [
                {
                    "id": a.id, "name": a.name, "color": a.color, "x": round(a.x, 3), "z": round(a.z, 3),
                    "rot_y": round(a.rot_y, 3), "anim": a.anim, "state": a.state, "status_badge": a.title,
                    "affinity": round(a.affinity, 1), "energy": round(a.energy, 1),
                    "bubble_text": a.bubble_text,
                    "point_target_pos": ({"x": a.point_target["x"], "z": a.point_target["z"],
                                          "ttl": max(0, a.point_target["expires"] - self.tick)}
                                         if a.point_target else None),
                    "inventory": list(a.inventory),
                }
                for a in self.agents.values()
            ],
            "quests": self.quests.mainline_payload(),
            "side_quests": self.quests.side_payload(),
            "active_quest": self.quests.active_quest_id,
            "live_dispatches": [d for d in self.live_dispatches if d.get("public")],
            "events": list(self.events[:8]),
            "starbook_feed": list(self.starbook[:12]),
            "dialogue_target": self.dialogue_target,
        }

    # ------------------------------------------------------------------ state
    def _saved_encounter(self) -> dict | None:
        e = self.encounter
        if not e:
            return None
        return {
            "speaker": e.speaker.id, "listener": e.listener.id, "topic": e.topic.mem_id if e.topic else None,
            "line": e.line, "bubble_from": e.bubble_from, "reply_from": e.reply_from, "finish_at": e.finish_at,
        }

    def _restore_encounter(self, state: dict) -> None:
        speaker, listener = self.agents[state["speaker"]], self.agents[state["listener"]]
        topic = next((m for m in self.memories[speaker.id].items if m.mem_id == state["topic"]), None)
        # If the process stopped before its background call returned, relay the source itself.
        # Replaying a saved turn must not bill the player for a second generation.
        line = state["line"] or (topic.text if topic else "今天的海风真舒服。")
        self.encounter = Encounter(speaker, listener, topic, (speaker.session_epoch, listener.session_epoch),
                                   state["bubble_from"], line, state["reply_from"], state["finish_at"])
        if state["reply_from"] > self.tick:
            speaker.bubble_text, speaker.bubble_until = line, state["reply_from"]
        elif state["finish_at"] > self.tick:
            listener.bubble_text, listener.bubble_until = "原来如此，我记下了。", state["finish_at"]

    def to_dict(self) -> dict:
        return {
            "companion": asdict(self.companion) if self.companion else None,
            "tick": self.tick, "minute": self.minute, "day": self.day, "seed": self.seed,
            "condition": self.condition.name,
            "player": {
                "x": self.player.x, "z": self.player.z, "rot_y": self.player.rot_y,
                "coins": self.player.coins, "inventory": self.player.inventory,
                "reputation": self.player.reputation,
                "side_quest_coins_earned": self.player.side_quest_coins_earned,
            },
            "agents": {
                a.id: {
                    "x": a.x, "z": a.z, "rot_y": a.rot_y, "energy": a.energy, "affinity": a.affinity,
                    "inventory": a.inventory, "state": a.state, "target_landmark": a.target_landmark,
                    "move_goal": a.move_goal,
                    "gifts_received": a.gifts_received, "pair_cooldowns": a.pair_cooldowns,
                }
                for a in self.agents.values()
            },
            "gossip_told": sorted(self.gossip_told), "encounter": self._saved_encounter(),
            "memories": {agent_id: store.to_dict() for agent_id, store in self.memories.items()},
            "quests": self.quests.to_dict(),
            "events": self.events,
            "starbook": self.starbook,
            "live_dispatches": self.live_dispatches,
            "unlocked_clues": self.unlocked_clues,
            "request_receipts": self.request_receipts,
            "budget": self.client.ledger.to_dict(),
        }

    def load_dict(self, payload: dict) -> None:
        self.tick = payload["tick"]
        self.minute = payload["minute"]
        self.day = payload["day"]
        player = payload["player"]
        self.player.x = player["x"]
        self.player.z = player["z"]
        self.player.rot_y = player.get("rot_y", 0.0)
        self.player.coins = player["coins"]
        self.player.inventory = list(player["inventory"])
        self.player.reputation = player.get("reputation", 0)
        self.player.side_quest_coins_earned = player.get("side_quest_coins_earned", 0)
        trip = payload.get("companion")
        self.companion = None
        if (trip and trip.get("agent_id") in self.agents and trip["agent_id"] != "bangboo"
                and (not trip.get("destination") or trip["destination"] in self.map.landmarks)):
            self.companion = Companion(**trip)
        for agent_id, state in payload["agents"].items():
            agent = self.agents[agent_id]
            agent.x, agent.z = state["x"], state["z"]
            agent.rot_y = state.get("rot_y", 0.0)
            agent.energy = state["energy"]
            agent.affinity = state["affinity"]
            agent.inventory = list(state["inventory"])
            agent.state = state.get("state", "IDLE")
            agent.target_landmark = state.get("target_landmark")
            goal = state.get("move_goal", "")
            agent.move_goal = goal if goal in self.map.landmarks or goal in self.agents else ""
            agent.gifts_received = dict(state.get("gifts_received", {}))
            agent.pair_cooldowns = dict(state.get("pair_cooldowns", {}))
            agent.path = []
        self._cancel_encounter()
        # A future created for the previous world must never populate the restored bubble.
        self.encounter_generation = None
        self.gossip_told = {tuple(edge) for edge in payload.get("gossip_told", [])}
        for agent_id, store_payload in payload["memories"].items():
            self.memories[agent_id].load_dict(store_payload)
        if payload.get("encounter"):
            self._restore_encounter(payload["encounter"])
        self.quests.load_dict(payload["quests"])
        self.events = payload.get("events", [])
        self.starbook = payload.get("starbook", [])
        self.live_dispatches = payload.get("live_dispatches", [])
        if "gossip_told" not in payload:
            self._upgrade_gossip_sources()
        self.unlocked_clues = payload.get("unlocked_clues", [])
        self.request_receipts = payload.get("request_receipts", {})
        self.client.ledger.load_dict(payload.get("budget", {}))


    def _upgrade_gossip_sources(self) -> None:
        """Recover provenance for factual sources from saves made before social diffusion."""
        self._seed_town_incidents()
        for actor in ("zhongli", "nicole"):
            for item in self.memories[actor].items:
                if item.source_type == "WITNESS" and item.created_tick == 0 and "虚数怀表" in item.text:
                    item.event_id, item.event_day, item.event_location = "watch-picked-up", 1, "workshop"
        latest = {d["event_id"]: d for d in self.live_dispatches}
        for record in latest.values():
            key = f"dispatch:{record['event_id']}:{record['tick']}"
            record["gossip_key"] = key
            for store in self.memories.values():
                for item in store.items:
                    if (item.source_type == "DISPATCH" and item.created_tick == record["tick"]
                            and self.map.landmark_label(record["new_landmark"]) in item.text
                            and item.game_time.startswith(f"Day {self.day} ")):
                        item.event_id, item.event_day, item.event_location = key, self.day, record["new_landmark"]
