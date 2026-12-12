"""Two independent tracks: the four-chapter mainline (690-coin baseline) and the C1 side quests.

Side-quest coins are booked separately in `side_quest_coins_earned` so the mainline settlement
stays a deterministic number regardless of how much side content a player does.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import world_data
from .geometry import distance

GEOLOGY_CLUE = "青灰星砂"
CHECKIN_RANGE = 4.0
RELAY = "S3_follow_directions"
EVENT_CUES = {
    "evt_curio_demo": ("演示", "测绘", "奇物展", "工坊活动"),
    "evt_night_photo": ("留影", "落日", "怪谈", "拍照会"),
}


@dataclass
class QuestState:
    quest_id: str
    accepted: bool = False
    stage: int = 0
    completed: bool = False
    asked_agents: list[str] = field(default_factory=list)
    visited: list[str] = field(default_factory=list)
    clue_known: bool = False

    @property
    def in_progress(self) -> bool:
        return self.accepted and not self.completed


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
            if state.in_progress:
                self.active_quest_id = quest_id
            response = {"ok": True, "already": True, "quest_id": quest_id}
            return self.world.remember_request(request_id, params, response)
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
        # Tracking controls the HUD. All accepted, unfinished commissions still confer standing.
        if (self.mainline["Q1_find_watch"].in_progress and agent_id == "nicole"
                and ("怀表" in message or "imaginary_watch" in message)):
            out["urgency"] = 25.0
            out["authorized"] = True
            out["hint"] = "联络官持有万事屋的寻物委托"
        if self.mainline["Q3_persuade_herta"].in_progress and self._asks_for_detector(agent_id, message):
            out["urgency"] = 25.0
            out["hint"] = "联络官持有万事屋的借用委托"
        return out

    @staticmethod
    def _asks_for_detector(agent_id: str, message: str) -> bool:
        return agent_id == "herta" and ("探测仪" in message or "detector" in message)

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
        if q3.in_progress:
            if "detector_device" in world.player.inventory:
                self._complete_mainline("Q3_persuade_herta")
            elif (self._asks_for_detector(agent.id, message) and not result.usage.get("degraded")
                  and result.gate.get("decision") == "COUNTER_OFFER"):
                q3.stage = 1

        self._visit_relay()
        for state in self.side.values():
            if state.in_progress and not state.clue_known:
                self._record_directions(state, agent, message, result)

    def _record_directions(self, state: QuestState, agent, message: str, result) -> None:
        definition = self._definition(state.quest_id)
        goal = definition["goal_landmark"]
        target = result.intent.target if result.intent.action == "point_at" else ""
        dispatch = definition.get("live_dispatch")
        if dispatch:
            event_id = dispatch["event_id"]
            if not any(cue in message for cue in EVENT_CUES.get(event_id, ())):
                return
            if state.quest_id == RELAY and state.stage == 0:
                self._start_relay(state, definition, agent.id, target)
                return
            if state.quest_id == RELAY and (state.stage < 2 or agent.id in state.asked_agents):
                return
            if target and target != goal:
                return
            if not target and self.world.map.landmark_name(goal) not in result.intent.speech:
                return
            record = next((row for row in reversed(self.world.live_dispatches)
                           if row["event_id"] == event_id), None)
            if not record or record["new_landmark"] != goal or not self._knows_dispatch(agent.id, result, record):
                return
            record["public"] = True
        else:
            # Q1 also points at the shop. A lead on the lost watch is not a question about supplies.
            place = next(lm for lm in world_data.briefing()["landmarks"] if lm["id"] == goal)
            if target != goal or not any(term in message for term in (place["name"], *place["keywords"])):
                return
        state.asked_agents.append(agent.id)
        state.visited.append(f"ask@{self.world.map.nearest_landmark(*agent.pos)}->{goal}")
        state.clue_known = True
        state.stage = 3 if state.quest_id == RELAY else 1

    def _start_relay(self, state: QuestState, definition: dict, agent_id: str, target: str) -> None:
        # Even a resident who has already heard the news cannot skip the independent confirmation.
        start = definition["start_landmark"]
        if distance(self.world.player.pos, self.world.map.landmark_center(start)) > 8.0:
            return
        if target not in (definition["waypoint_landmark"], definition["goal_landmark"]):
            return
        state.asked_agents.append(agent_id)
        state.visited.append(f"ask@{start}->{target}")
        state.stage = 1

    def _knows_dispatch(self, agent_id: str, result, record: dict) -> bool:
        # Verify the exact edition in this turn's authorized evidence, never a place-name match alone.
        recalled = {item["id"] for item in result.inspector["retrieved_memories"]}
        visible, _ = self.world.memories[agent_id].visible("player")
        return any(item.mem_id in recalled and item.source_type in {"DISPATCH", "HEARSAY"}
                   and item.event_id and item.event_id == record.get("gossip_key")
                   and item.event_location == record["new_landmark"] for item in visible)

    def _visit_relay(self) -> None:
        state = self.side[RELAY]
        if state.in_progress and state.stage == 1:
            waypoint = self._definition(RELAY)["waypoint_landmark"]
            if self.world.map.landmark_at(*self.world.player.pos, radius=CHECKIN_RANGE) == waypoint:
                state.visited.append(f"reach@{waypoint}")
                state.stage = 2

    # ------------------------------------------------------------------ board
    def checkin(self, landmark_id: str | None = None, request_id: str | None = None) -> dict:
        world = self.world
        position = world.player.pos
        here = world.map.landmark_at(*position, radius=CHECKIN_RANGE)
        params = {"landmark": landmark_id or here}
        cached = world.lookup_request(request_id, params)
        if cached is not None:
            return cached
        if not here or (landmark_id is not None and landmark_id != here):
            return {"ok": False, "error": "not_at_landmark"}
        self._visit_relay()
        for quest_id, state in self.side.items():
            if not state.in_progress:
                continue
            definition = self._definition(quest_id)
            goal = definition.get("goal_landmark")
            if here == definition.get("waypoint_landmark") and state.stage == 2:
                return {"ok": False, "error": "waypoint_reached",
                        "message": "这里只是中继点，找个知情的居民再问一次路吧。"}
            if goal and here != goal:
                if here == (definition.get("live_dispatch") or {}).get("old_landmark"):
                    return {"ok": False, "error": "venue_moved",
                            "message": "场地挂着临时改期告示，去问问路过的居民吧。"}
                continue
            if goal and here == goal:
                if quest_id == RELAY and state.stage < 2:
                    return {"ok": False, "error": "skip_waypoint",
                            "message": "先在观海木栈道附近问路，再按指引前往中继点。"}
                if definition.get("require_ask_first") and not state.clue_known:
                    return {"ok": False, "error": "ask_first",
                            "message": "先向居民打听到确切去向，再来签到。"}
                state.completed = True
                state.stage += 1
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
        self._visit_relay()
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
            stage = state.stage
            # The tea can be bought before asking, or given away again. Guide from the live inventory.
            if state.quest_id == "Q2_gift_prep" and state.in_progress and stage >= 1:
                stage = 2 if "tea_snack" in self.world.player.inventory else 1
            out.append({
                "quest_id": quest["quest_id"], "title": quest["title"], "description": quest["description"],
                "steps": quest["steps"], "reward_coins": quest["reward_coins"],
                "accepted": state.accepted, "stage": stage, "completed": state.completed,
                "track": "mainline",
            })
        return out

    def _side_steps(self, quest: dict, state: QuestState) -> list[str]:
        destination = self.world.map.landmark_name(quest["goal_landmark"]) if state.clue_known else "打听到的地点"
        if state.quest_id == RELAY:
            waypoint = self.world.map.landmark_name(quest["waypoint_landmark"]) if state.stage else "中继点"
            witnesses = quest["live_dispatch"]["initial_witnesses"]
            guides = "或".join(self.world.agents[key].name for key in witnesses if key not in state.asked_agents[:1])
            return [
                "在观海木栈道找钟离问留影会，也可以请居民同行到栈道再问",
                f"前往{waypoint}核实消息",
                f"再向另一位知情人询问留影会，可找{guides}",
                f"到{destination}按 F 签到",
            ]
        if quest.get("live_dispatch"):
            return ["向居民打听奇物演示的最新场地", f"到{destination}按 F 签到"]
        return ["打听哪里能买到佐茶的点心", f"到{destination}按 F 打开摊位，选择签到"]

    def side_payload(self) -> list[dict]:
        out = []
        for quest in world_data.side_quests():
            state = self.side[quest["quest_id"]]
            out.append({
                "quest_id": quest["quest_id"], "title": quest["title"],
                "description": quest["board_prompt"], "c1_archetype": quest["c1_archetype"],
                "steps": self._side_steps(quest, state),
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
            "side_progress_version": 2,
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
            state = QuestState(**value)
            if payload.get("side_progress_version", 1) < 2:
                self._restore_legacy_progress(state)
            self.side[key] = state
        self.log = payload.get("log", [])

    def _restore_legacy_progress(self, state: QuestState) -> None:
        if state.quest_id != RELAY:
            state.stage = 2 if state.completed else int(state.clue_known)
            return
        if state.completed:
            state.stage = 4
            return
        # The old journal did not tie each answer to its speaker. Only one recorded speaker
        # permits recovering the first hop; otherwise the two answers need to be verified anew.
        relay = self._definition(RELAY)
        waypoint = relay["waypoint_landmark"]
        first = f"ask@{relay['start_landmark']}->{waypoint}"
        state.clue_known = False
        if first in state.visited and len(state.asked_agents) == 1:
            later = state.visited[state.visited.index(first) + 1:]
            state.stage = 2 if f"reach@{waypoint}" in later else 1
        else:
            state.stage = 0
            state.asked_agents = []
            state.visited = []
