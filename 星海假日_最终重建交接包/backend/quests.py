"""Two independent tracks: the four-chapter mainline (690-coin baseline) and the C1 side quests.

Side-quest coins are booked separately in `side_quest_coins_earned` so the mainline settlement
stays a deterministic number regardless of how much side content a player does.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .config import ITEM_LABELS
from . import world_data

GEOLOGY_CLUE = "青灰星砂"
CHECKIN_RANGE = 2.5


@dataclass
class QuestState:
    quest_id: str
    accepted: bool = False
    stage: int = 0
    completed: bool = False
    asked_agents: list[str] = field(default_factory=list)
    visited: list[str] = field(default_factory=list)
    clue_known: bool = False


class QuestDirector:
    def __init__(self, world) -> None:
        self.world = world
        self.mainline = {q["quest_id"]: QuestState(q["quest_id"]) for q in world_data.mainline_quests()}
        self.side = {q["quest_id"]: QuestState(q["quest_id"]) for q in world_data.side_quests()}
        self.active_quest_id: str | None = None
        self.mainline_coins_earned = 0
        self.log: list[dict] = []

    # ------------------------------------------------------------------ board
    def accept(self, quest_id: str, request_id: str | None = None) -> dict:
        params = {"quest_id": quest_id}
        cached = self.world.lookup_request(request_id, params)
        if cached is not None:
            return cached
        state = self.mainline.get(quest_id) or self.side.get(quest_id)
        if state is None:
            return {"ok": False, "error": "unknown_quest"}
        if state.accepted:
            return {"ok": True, "already": True, "quest_id": quest_id}
        if quest_id in self.mainline:
            order = {q["quest_id"]: q["order"] for q in world_data.mainline_quests()}[quest_id]
            for other in world_data.mainline_quests():
                if other["order"] < order and not self.mainline[other["quest_id"]].completed:
                    return {"ok": False, "error": "previous_chapter_unfinished",
                            "blocking": other["quest_id"]}
        state.accepted = True
        self.active_quest_id = quest_id
        definition = self._definition(quest_id)
        if quest_id in self.side and definition.get("live_dispatch"):
            record = self.world.apply_live_dispatch(definition["live_dispatch"])
            self.log.append({"tick": self.world.tick, "quest_id": quest_id, "event": "live_dispatch",
                             "detail": record})
        self.world.log_event(f"接下委托：{definition['title']}")
        response = {"ok": True, "quest_id": quest_id, "title": definition["title"]}
        return self.world.remember_request(request_id, params, response)

    def _definition(self, quest_id: str) -> dict:
        for quest in world_data.mainline_quests():
            if quest["quest_id"] == quest_id:
                return quest
        for quest in world_data.side_quests():
            if quest["quest_id"] == quest_id:
                return quest
        return {}

    # ------------------------------------------------------------------- chat
    def chat_modifiers(self, agent_id: str, message: str) -> dict:
        """Having an open commission gives the player standing, never a free pass."""
        out = {"urgency": 0.0, "authorized": False, "hint": ""}
        quest_id = self.active_quest_id
        if not quest_id:
            return out
        if quest_id == "Q1_find_watch" and agent_id == "nicole" and ("怀表" in message or "imaginary_watch" in message):
            out["urgency"] = 25.0
            out["authorized"] = True
            out["hint"] = "联络官持有万事屋的寻物委托"
        if quest_id == "Q3_persuade_herta" and agent_id == "herta" and ("探测仪" in message or "detector" in message):
            out["urgency"] = 25.0
            out["hint"] = "联络官持有万事屋的借用委托"
        return out

    def on_chat(self, agent, message: str, result) -> None:
        world = self.world
        speech = result.intent.speech
        target = result.intent.target

        if GEOLOGY_CLUE in speech or "古海蚀层" in speech:
            if GEOLOGY_CLUE not in world.unlocked_clues:
                world.unlocked_clues.append(GEOLOGY_CLUE)
                world.log_event("记下了喷泉石材的地质线索：古海蚀层青灰星砂。")

        q1 = self.mainline["Q1_find_watch"]
        if q1.accepted and not q1.completed and q1.stage == 0:
            mentions_shop = target == "shop" or "狡兔奇物摊" in speech or "妮可" in speech
            if mentions_shop and ("怀表" in speech or "拾起" in speech or "捡到" in speech or agent.id == "zhongli"):
                q1.stage = 1
                q1.clue_known = True
                world.log_event("线索推进：怀表被人拾走，去狡兔奇物摊问问。")
        if q1.accepted and not q1.completed and "imaginary_watch" in world.player.inventory:
            self._complete_mainline("Q1_find_watch")

        q2 = self.mainline["Q2_gift_prep"]
        if q2.accepted and not q2.completed:
            if agent.id == "zhongli" and q2.stage == 0 and any(k in speech for k in ("茶", "点心", "甜", "清淡")):
                q2.stage = 1
                world.log_event("打听到钟离的下午茶口味。")
            if "tea_snack" in agent.inventory and agent.id == "zhongli":
                self._complete_mainline("Q2_gift_prep")

        q3 = self.mainline["Q3_persuade_herta"]
        if q3.accepted and not q3.completed and "detector_device" in world.player.inventory:
            self._complete_mainline("Q3_persuade_herta")

        for quest_id, state in self.side.items():
            if not state.accepted or state.completed:
                continue
            definition = self._definition(quest_id)
            if agent.id not in state.asked_agents:
                state.asked_agents.append(agent.id)
            if result.intent.action == "point_at" and result.intent.target:
                state.visited.append(f"ask@{self._landmark_of(agent)}->{result.intent.target}")
                if result.intent.target == definition.get("goal_landmark"):
                    state.clue_known = True
                    state.stage = max(state.stage, 2)
                elif result.intent.target == definition.get("waypoint_landmark"):
                    state.stage = max(state.stage, 1)
            if quest_id == "S2_event_dispatch":
                dispatch = definition["live_dispatch"]
                if world.map.landmark_name(dispatch["new_landmark"]) in speech:
                    state.clue_known = True
                    state.stage = max(state.stage, 2)
                    for record in world.live_dispatches:
                        if record["event_id"] == dispatch["event_id"]:
                            record["public"] = True

    def _landmark_of(self, agent) -> str:
        return self.world.map.landmark_at(agent.x, agent.z, radius=6.0) or \
            self.world.map.nearest_landmark(agent.x, agent.z)

    # ------------------------------------------------------------------ board
    def checkin(self, landmark_id: str | None = None, request_id: str | None = None) -> dict:
        world = self.world
        position = world.player.pos
        here = world.map.landmark_at(*position, radius=4.0)
        params = {"landmark": landmark_id or here}
        cached = world.lookup_request(request_id, params)
        if cached is not None:
            return cached
        if not here or (landmark_id is not None and landmark_id != here):
            return {"ok": False, "error": "not_at_landmark"}
        for quest_id, state in self.side.items():
            if not state.accepted or state.completed:
                continue
            definition = self._definition(quest_id)
            goal = definition.get("goal_landmark")
            if here == definition.get("waypoint_landmark") and state.stage < 2:
                state.stage = max(state.stage, 1)
                state.visited.append(f"reach@{here}")
                return {"ok": False, "error": "waypoint_reached",
                        "message": "这里只是中继点，找个知情的居民再问一次路吧。"}
            if goal and here != goal:
                if here == (definition.get("live_dispatch") or {}).get("old_landmark"):
                    return {"ok": False, "error": "venue_moved",
                            "message": "场地挂着临时改期告示，去问问路过的居民吧。"}
                continue
            if goal and here == goal:
                if definition.get("require_ask_first") and not state.clue_known:
                    return {"ok": False, "error": "ask_first",
                            "message": "先向居民打听到确切去向，再来签到。"}
                if quest_id == "S3_follow_directions" and state.stage < 1:
                    return {"ok": False, "error": "skip_waypoint",
                            "message": "这趟寻访要按指路一跳跳走，先到中继点问清楚。"}
                state.completed = True
                reward = definition["reward_coins"]
                world.player.coins += reward
                world.player.side_quest_coins_earned += reward
                world.player.reputation += 1
                world.log_event(f"支线完成：{definition['title']}（+{reward} 币，计入支线账目）")
                response = {"ok": True, "quest_id": quest_id, "reward_coins": reward,
                            "coins": world.player.coins,
                            "side_quest_coins_earned": world.player.side_quest_coins_earned}
                if self.active_quest_id == quest_id:
                    self.active_quest_id = None
                return world.remember_request(request_id, params, response)
        return {"ok": False, "error": "nothing_to_checkin_here"}

    def on_roundtable(self, result) -> None:
        q4 = self.mainline["Q4_weekend_trip"]
        if not q4.accepted or q4.completed:
            return
        if result.metrics.get("all_approve") and result.metrics.get("macro_pass"):
            self._complete_mainline("Q4_weekend_trip")
        else:
            self.world.log_event("圆桌没有达成全员一致，方案还得再谈。")

    def on_tick(self) -> None:
        q2 = self.mainline["Q2_gift_prep"]
        if q2.accepted and not q2.completed and "tea_snack" in self.world.agents["zhongli"].inventory:
            self._complete_mainline("Q2_gift_prep")

    def _complete_mainline(self, quest_id: str) -> None:
        state = self.mainline[quest_id]
        if state.completed:
            return
        definition = self._definition(quest_id)
        state.completed = True
        state.stage = len(definition.get("steps", []))
        reward = definition["reward_coins"]
        self.world.player.coins += reward
        self.mainline_coins_earned += reward
        self.world.player.reputation += 2
        self.world.log_event(f"主线完成：{definition['title']}（+{reward} 币）")
        if self.active_quest_id == quest_id:
            self.active_quest_id = None
        self.log.append({"tick": self.world.tick, "quest_id": quest_id, "event": "completed"})

    # --------------------------------------------------------------- payloads
    def mainline_payload(self) -> list[dict]:
        out = []
        for quest in world_data.mainline_quests():
            state = self.mainline[quest["quest_id"]]
            out.append({
                "quest_id": quest["quest_id"], "title": quest["title"], "description": quest["description"],
                "steps": quest["steps"], "reward_coins": quest["reward_coins"],
                "accepted": state.accepted, "stage": state.stage, "completed": state.completed,
                "track": "mainline",
            })
        return out

    def side_payload(self) -> list[dict]:
        out = []
        for quest in world_data.side_quests():
            state = self.side[quest["quest_id"]]
            out.append({
                "quest_id": quest["quest_id"], "title": quest["title"],
                "description": quest["board_prompt"], "c1_archetype": quest["c1_archetype"],
                "reward_coins": quest["reward_coins"], "accepted": state.accepted,
                "stage": state.stage, "completed": state.completed,
                "goal_hint_unlocked": state.clue_known, "track": "side",
            })
        return out

    def summary(self) -> dict:
        return {
            "mainline_completed": [q for q, s in self.mainline.items() if s.completed],
            "side_completed": [q for q, s in self.side.items() if s.completed],
            "mainline_coins_earned": self.mainline_coins_earned,
            "side_quest_coins_earned": self.world.player.side_quest_coins_earned,
            "coins": self.world.player.coins,
            "inventory": list(self.world.player.inventory),
        }

    def to_dict(self) -> dict:
        return {
            "active": self.active_quest_id,
            "mainline_coins_earned": self.mainline_coins_earned,
            "mainline": {k: vars(v) for k, v in self.mainline.items()},
            "side": {k: vars(v) for k, v in self.side.items()},
            "log": self.log,
        }

    def load_dict(self, payload: dict) -> None:
        self.active_quest_id = payload.get("active")
        self.mainline_coins_earned = payload.get("mainline_coins_earned", 0)
        for key, value in payload.get("mainline", {}).items():
            self.mainline[key] = QuestState(**value)
        for key, value in payload.get("side", {}).items():
            self.side[key] = QuestState(**value)
        self.log = payload.get("log", [])
