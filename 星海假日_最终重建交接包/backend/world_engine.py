"""Authoritative world simulation.

Everything high-frequency is deterministic Python with zero tokens: A* walking, the daily
schedule, energy and resting, the 8 m witness scan, encounter scheduling, money and inventory.
The model is only woken for social turns, and whatever it returns passes through the sandbox in
agent_brain before it can touch world state.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

from .agent_brain import AgentBrain, ChatContext, ChatResult
from .conditions import Condition, get_condition
from .config import (
    ENCOUNTER_PAIR_COOLDOWN_TICKS,
    ENCOUNTER_RANGE,
    FOLLOW_LEASE_TICKS,
    INTERACT_RANGE,
    ITEM_LABELS,
    MAX_CONCURRENT_NPC_CHATS,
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
from .memory_store import MemoryStore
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
    follow_until: int = 0
    following: bool = False
    pair_cooldowns: dict[str, int] = field(default_factory=dict)
    sighting_log: dict[str, int] = field(default_factory=dict)
    repeat_nag: int = 0
    last_request_signature: str = ""
    gifts_received: dict[str, int] = field(default_factory=dict)

    @property
    def pos(self) -> tuple[float, float]:
        return (self.x, self.z)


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
        self.encounter_active = 0
        self.encounter_log: list[dict] = []
        self.request_receipts: dict[str, dict] = {}
        self.roundtable_result = None
        self.last_roundtable = None

        spawn_world = self.map.grid_to_world(*self.map.spawn)
        # Face the agency (north) on spawn so the first frame looks at the town, not the sea.
        self.player = Player(x=spawn_world[0], z=spawn_world[1], rot_y=math.pi)
        self.agents: dict[str, Agent] = {}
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
                public = True
                for entry in persona.get("lore_index", {}).values():
                    if entry.get("source") and text[:6] in text and entry.get("public") is False:
                        public = public
                store.add(text, "LORE", 0, stamp, world_tag=card["world_tag"], seen_by=[agent_id],
                          strength=2.0, topic_tags=[f"lore{index}"])
        # Q1 ground truth: Nicole picked the watch up in front of Zhongli this morning.
        watch_line_witness = (
            f"今天上午我在{self.map.landmark_label('workshop')}附近，"
            f"亲眼看见妮可拾起一枚虚数怀表，随后往{self.map.landmark_label('shop')}方向去了。")
        self.memories["zhongli"].add(watch_line_witness, "WITNESS", 0, stamp, seen_by=["zhongli"], strength=2.5)
        self.memories["nicole"].add(
            f"今天上午我在{self.map.landmark_label('workshop')}门口捡到一枚虚数怀表，"
            f"先收在{self.map.landmark_label('shop')}的柜台里等失主。",
            "WITNESS", 0, stamp, seen_by=["nicole"], strength=2.5)
        self.memories["herta"].add(
            f"我的虚数测绘怀表今早遗失在{self.map.landmark_label('workshop')}门口。",
            "SEED", 0, stamp, seen_by=["herta"], strength=2.0)
        # Q3 information route: the fountain stone is Zhongli's geology clue.
        self.memories["zhongli"].add(
            f"{self.map.landmark_label('fountain')}的石砖取自古海蚀层，青灰星砂的纹路能看出当年水势。",
            "WITNESS", 0, stamp, seen_by=["zhongli"], strength=2.0, topic_tags=["geology"])
        self.starbook.append({
            "id": "sb_open", "author": "pompom", "author_name": "帕姆", "time": self.clock_label(),
            "location": "agency", "location_label": self.map.landmark_label("agency"),
            "text": "海风正好，今日的委托已经挂上公告栏啦！"})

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

    def _scheduled_landmark(self, card: dict, hour: int) -> str:
        for slot in card["daily_schedule"]:
            if slot["start_hour"] <= hour < slot["end_hour"]:
                return slot["landmark"]
        return card["daily_schedule"][0]["landmark"]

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
        for agent in self.agents.values():
            self._update_agent(agent)
        self._update_player()
        if self.tick % WITNESS_SCAN_EVERY == 0:
            self._witness_scan()
        if self.enable_encounters and self.tick % 15 == 0:
            self._maybe_encounter()
        self.quests.on_tick()

    def _on_new_day(self) -> None:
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
        if agent.following and self.tick < agent.follow_until:
            self._walk_towards(agent, self.player.pos, stop_at=2.0)
            agent.state = "FOLLOW"
            return
        if agent.following and self.tick >= agent.follow_until:
            agent.following = False
            agent.target_landmark = None
            self.log_event(f"{agent.name}结束同行，回到自己的行程。")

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
        if self.encounter_active >= MAX_CONCURRENT_NPC_CHATS:
            return
        candidates = [
            a for a in self.agents.values()
            if a.id != "bangboo" and not a.talking_to_player and a.state in {"IDLE", "WALKING"} and not a.bubble_queue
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

    NEWS_CUES = ("改", "移至", "推迟", "返潮", "加收", "拾起", "捡到", "遗失", "临时")

    def _topic_for(self, speaker: Agent, listener: Agent | None = None) -> tuple[str, str] | None:
        """L19: live town news the speaker saw first-hand outranks backstory.

        Backstory may only be shared with someone from the same world (or if it is public), so
        gossip can never become a cross-franchise spoiler channel."""
        store = self.memories[speaker.id]
        listener_tag = listener.world_tag if listener else "PUBLIC"
        heard = {item.text for item in self.memories[listener.id].items} if listener else set()
        for item in reversed(store.items):
            if item.source_type not in {"WITNESS", "DISPATCH", "SEED"}:
                continue
            if not any(cue in item.text for cue in self.NEWS_CUES):
                continue
            if any(item.text in text for text in heard):
                continue
            return item.text, item.source_type
        for item in store.items:
            if item.source_type != "LORE" or item.world_tag not in ("PUBLIC", listener_tag):
                continue
            if any(item.text in text for text in heard):
                continue
            return item.text, item.source_type
        return None

    def _run_encounter(self, first: Agent, second: Agent) -> None:
        topic = self._topic_for(first, second)
        speaker, listener = first, second
        if not topic:
            topic = self._topic_for(second, first)
            speaker, listener = second, first
        if not topic:
            return
        self.encounter_active += 1
        stamp = self.game_time_label()
        epoch = speaker.session_epoch
        line_a = self._encounter_line(speaker, listener, topic[0])
        line_b = "原来如此，我记下了。"
        for agent, line in ((speaker, line_a), (listener, line_b)):
            ticks = max(BUBBLE_MIN_TICKS, min(BUBBLE_MAX_TICKS, int(len(line) * 1.6)))
            agent.bubble_queue.append((line, ticks))
        cooldown_tick = self.tick + ENCOUNTER_PAIR_COOLDOWN_TICKS
        speaker.pair_cooldowns[listener.id] = cooldown_tick
        listener.pair_cooldowns[speaker.id] = cooldown_tick
        if speaker.session_epoch == epoch and not listener.talking_to_player:
            self.memories[listener.id].add(
                f"{speaker.name}说过：「{line_a}」", "HEARSAY", self.tick, stamp,
                seen_by=[listener.id], world_tag=topic[1] == "LORE" and speaker.world_tag or "PUBLIC",
                strength=1.2)
            self.encounter_log.append({"tick": self.tick, "speaker": speaker.id, "listener": listener.id,
                                       "text": line_a})
            self._post_starbook(speaker.id, line_a)
        self.encounter_active -= 1

    def _encounter_line(self, speaker: Agent, listener: Agent, topic_text: str) -> str:
        """Street-corner gossip is a System-2 turn, so it goes through the model and the ledger."""
        card = world_data.characters()[speaker.id]
        here = self.map.landmark_at(speaker.x, speaker.z, radius=6.0) or \
            self.map.nearest_landmark(speaker.x, speaker.z)
        payload = PromptPayload(
            agent_id=speaker.id, agent_name=speaker.name,
            persona_style=card["persona_core"]["speaking_style"],
            style_exemplars=card["persona_core"]["style_exemplars"][:4],
            world_tag=card["world_tag"], game_time=self.game_time_label(),
            location_label=self.map.landmark_label(here),
            player_message=f"你在路上遇到了{listener.name}，把你今天亲眼见到的要紧事说给对方听。",
            listener=listener.id,
            memories=[{"text": topic_text, "source_type": "WITNESS", "score": 1.0}],
            allowed_actions=["none"], kind="encounter")
        intent, _ = self.client.complete(payload, kind="encounter")
        return intent.speech or topic_text

    def force_encounter(self, first_id: str, second_id: str) -> dict:
        """Stage a street-corner encounter on demand (demo + tests) through the normal path."""
        first, second = self.agents.get(first_id), self.agents.get(second_id)
        if not first or not second:
            return {"ok": False, "error": "unknown_agent"}
        if distance(first.pos, second.pos) > ENCOUNTER_RANGE:
            second.x, second.z = first.x + 1.6, first.z + 0.6
            second.path = []
        first.pair_cooldowns.pop(second.id, None)
        second.pair_cooldowns.pop(first.id, None)
        before = len(self.encounter_log)
        self._run_encounter(first, second)
        return {"ok": len(self.encounter_log) > before, "speaker": first_id, "listener": second_id,
                "log": self.encounter_log[-1] if self.encounter_log else None}

    def _post_starbook(self, author_id: str, text: str) -> None:
        landmark_id = self.map.landmark_at(self.agents[author_id].x, self.agents[author_id].z, radius=8.0) \
            or self.map.nearest_landmark(self.agents[author_id].x, self.agents[author_id].z)
        self.starbook.insert(0, {
            "id": f"sb_{self.tick}_{author_id}",
            "author": author_id,
            "author_name": self.agents[author_id].name,
            "time": self.clock_label(),
            "location": landmark_id,
            "location_label": self.map.landmark_label(landmark_id),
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
        for agent_id in dispatch.get("initial_witnesses", []):
            if agent_id in self.memories:
                self.memories[agent_id].add(text, "DISPATCH", self.tick, stamp, seen_by=[agent_id], strength=2.5)
        self.live_dispatches.append(record)
        self.log_event(text)
        return record

    def log_event(self, text: str) -> None:
        self.events.insert(0, {"tick": self.tick, "time": self.clock_label(), "text": text})
        del self.events[20:]

    # ------------------------------------------------------------------- chat
    def nearby_agents(self, origin: tuple[float, float], radius: float = INTERACT_RANGE) -> list[Agent]:
        return [a for a in self.agents.values() if distance(a.pos, origin) <= radius]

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
        agent = self.agents.get(agent_id)
        if agent is None:
            return {"error": f"unknown agent {agent_id}"}
        if agent_id == "bangboo":
            return self._shop_chat(message)
        if enforce_range and distance(agent.pos, self.player.pos) > INTERACT_RANGE + 1.5:
            return {"error": "too_far", "speech": "（距离太远了，走近些再说话。）"}

        agent.session_epoch += 1
        agent.talking_to_player = True
        agent.schedule_frozen_until = self.tick + 600
        self.paused_by_chat = False
        self.dialogue_target = agent_id
        agent.bubble_queue.clear()

        signature = message.strip()[:12]
        if signature and signature == agent.last_request_signature:
            agent.repeat_nag += 1
        else:
            agent.repeat_nag = 0
        agent.last_request_signature = signature

        gift_item = offered_item_id if offer_mode == "gift" else None
        ctx = self._chat_context(agent, message, offered_item_id, listener)
        result: ChatResult = self.brain.respond(ctx, self.memories[agent_id])
        self._apply_intent(agent, result)

        stamp = self.game_time_label()
        store = self.memories[agent_id]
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
        ctx = ChatContext(
            agent_id=agent.id,
            listener=listener,
            player_message=message,
            game_time=self.game_time_label(),
            day=self.day,
            tick=self.tick,
            location_label=self.map.landmark_label(landmark_id),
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
            agent.following = True
            agent.follow_until = self.tick + FOLLOW_LEASE_TICKS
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
        if target and target in self.agents:
            self.agents[target].talking_to_player = False
            self.agents[target].schedule_frozen_until = 0
        self.dialogue_target = None
        return {"ok": True}

    def _shop_chat(self, message: str) -> dict:
        lines = ["嗯呢！（今日营业。）", "嗯呢嗯呢！（冰美式三十币。）", "嗯呢！（茶点五十币。）"]
        return {"agent_id": "bangboo", "name": "招财邦布", "speech": lines[len(message) % len(lines)],
                "emotion": "neutral", "action": "none", "target": "",
                "inspector_debug": {"mode": "scripted_L1", "retrieved_memories": [], "blocked_memories": [],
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
        receipt = self._receipt(request_id, {"topic_id": topic_id, "mode": moderator_mode})
        if receipt is not None:
            return receipt
        participant_ids = participants or ["zhongli", "herta", "aventurine", "nicole"]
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
            if incident and agent_id in incident["witness_agents"]:
                incident_text = incident["memory_text"]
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
            "turns": result.turns,
            "final_plan": result.final_plan,
            "votes": result.votes,
            "metrics": result.metrics,
        }
        return self._store_receipt(request_id, payload)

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
    def to_dict(self) -> dict:
        return {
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
                    "gifts_received": a.gifts_received,
                }
                for a in self.agents.values()
            },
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
        for agent_id, state in payload["agents"].items():
            agent = self.agents[agent_id]
            agent.x, agent.z = state["x"], state["z"]
            agent.rot_y = state.get("rot_y", 0.0)
            agent.energy = state["energy"]
            agent.affinity = state["affinity"]
            agent.inventory = list(state["inventory"])
            agent.state = state.get("state", "IDLE")
            agent.target_landmark = state.get("target_landmark")
            agent.gifts_received = dict(state.get("gifts_received", {}))
            agent.path = []
        for agent_id, store_payload in payload["memories"].items():
            self.memories[agent_id].load_dict(store_payload)
        self.quests.load_dict(payload["quests"])
        self.events = payload.get("events", [])
        self.starbook = payload.get("starbook", [])
        self.live_dispatches = payload.get("live_dispatches", [])
        self.unlocked_clues = payload.get("unlocked_clues", [])
        self.request_receipts = payload.get("request_receipts", {})
        self.client.ledger.load_dict(payload.get("budget", {}))
