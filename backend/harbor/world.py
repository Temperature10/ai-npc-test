"""A single ephemeral harbor. All commands use verified positions and local receipts."""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from time import perf_counter
from uuid import uuid4

from .. import world_data
from ..budget import BudgetExceeded
from ..companion import Companion
from ..conditions import get_condition
from ..config import INTERACT_RANGE, LLMConfig, PLAYER_SPEED, PLAYER_SPRINT_SPEED, TICK_SECONDS, WITNESS_RANGE
from ..llm_client import LLMClient
from ..player_identity import player_identity, seed_player_identity
from .dialogue import HarborTurn, OfferPrompt, Requests, offer_speech, used_evidence
from .exchange import ACTIONS, Inventory
from . import embedding
from .knowledge import ADAPTIVE_MODES, QuestNotice, ResidentMemory
from .life import Day, Plan
from .map import POSTS, harbor
from .motion import CLEARANCE, Body
from .solids import surface
from .planning import FreeTime
from .seating import Seating
from .quests import Quest, TITLES
from .social import Encounter
from .upstream.agentbench_status import SampleStatus
from .voices import HarborBrain

RESIDENTS = tuple(world_data.LLM_AGENTS)
START_MINUTE = 9 * 60
STEP = TICK_SECONDS
MOTION_STEPS = 4
MOTION_STEP = STEP / MOTION_STEPS


@dataclass
class Resident:
    id: str
    ranker: str
    body: Body = field(init=False)
    day: Day = field(init=False)
    leisure: FreeTime = field(default_factory=FreeTime)
    memory: ResidentMemory = field(init=False)
    activity: str = ""
    speech: str = ""
    until: int = 0
    epoch: int = 0
    busy: bool = False
    hold: int = 0
    witnessed: set[str] = field(default_factory=set)
    requests: Requests = field(default_factory=Requests)

    def __post_init__(self):
        site, self.activity, _ = POSTS[self.id]
        self.body = Body(surface().at(harbor().neighbor(harbor().points[site], 2)), yaw=-math.pi / 2)
        self.day = Day(self.id)
        self.memory = ResidentMemory(self.id, self.ranker)
        seed_player_identity(self.memory)

    @property
    def name(self):
        return world_data.display_name(self.id)

    def say(self, line, tick):
        self.speech, self.until = line, tick + 28

    def view(self, tick):
        return {"id": self.id, "name": self.name, "activity": self.activity,
                "speech": self.speech if tick < self.until else "", **self.body.view()}


class HarborWorld:
    def __init__(self, seed: int = 42, ranker: str = "recent", client: LLMClient | None = None):
        self.map = harbor()
        self.seed, self.ranker = seed, ranker
        self.adaptive = ranker in ADAPTIVE_MODES
        self.rng = random.Random(seed)
        self.tick = 0
        self.motion_tick = 0
        self.live_social = not (client is None or client.config.is_mock)
        self.allow_encounters = not self.live_social
        self.player = Body(self.map.points["agency"])
        self.player.yaw = math.pi / 2
        self.people = {who: Resident(who, ranker) for who in POSTS}
        Body.share_space(self.player, *(person.body for person in self.people.values()))
        self.seating = Seating()
        self.client = client or LLMClient(LLMConfig())
        self.brain = HarborBrain(self.client, get_condition("Ours"), town=self.map.briefing(untimed=True))
        self.inventory = Inventory()
        self.completed: set[str] = set()
        self.quests = {k: Quest(k, seed) for k in TITLES}
        self.active = "explore"
        self.companion: Companion | None = None
        self.encounter: Encounter | None = None
        self.outings: dict[tuple[str, str], Plan] = {}
        self.cooldowns: dict[tuple, int] = {}
        self.next_invite = 45
        self.controls = (0., 0., False)
        self.destination = ""
        self.chatting = ""
        self.events: list[dict] = []
        # Separate from the session access token. All traces stay inside this world.
        self.trace_group = uuid4().hex[:10]
        self.trace_count = 0
        self.decisions: list[dict] = []
        self.walk_key = ""
        self.walk_count = 0
        self.last_proposal = ""
        self.corrected = False
        self.pending_correction = False
        self.delivered = False
        self._issue_quests()
        # Staggered needs make the first minute observable and deterministic.
        self.people["zhongli"].day.needs.fun = 19
        self.people["nicole"].day.needs.hunger = 71
        self.people["aventurine"].day.needs.social = 29

    @property
    def minute(self):
        return START_MINUTE + self.tick // 10

    @property
    def date(self):
        return self.minute // 1440 + 1

    @property
    def stamp(self):
        return f"{self.minute // 60 % 24:02d}:{self.minute % 60:02d}"

    @property
    def quest(self):
        return self.quests[self.active]

    def log(self, kind, text, **details):
        self.events.append({"kind": kind, "tick": self.tick, "time": self.stamp, "text": text, **details})
        del self.events[:-120]

    def _trace(self, who, purpose, action, reason, sources=(), *, used=(), usage=None, receipt="",
               read=0., check=0., repeats=0, candidates=(), matches=(), core_ids=()):
        """Only IDs, timings and fixed decision labels. Never log the player's text or API config."""
        self.trace_count += 1
        usage = usage or {}
        score_fields = ("id", "source", "score", "route", "relevance", "importance", "retention", "cooldown")
        if self.ranker == "hybrid":
            score_fields += ("bm25", "semantic", "context", "embedding")
        self.decisions.append({
            "id": f"{self.trace_group}-{self.trace_count}", "tick": self.tick, "who": who,
            "purpose": purpose, "action": action, "reason": reason, "receipt": receipt,
            "sources": list(sources), "used": list(used), "repeats": repeats, "candidates": list(candidates),
            "matches": [{k: m[k] for k in score_fields if k in m} for m in matches],
            **({"core_ids": list(core_ids)} if core_ids else {}),
            "read_ms": round(read, 2), "model_ms": usage.get("latency_ms", 0), "check_ms": round(check, 2),
            "tokens": usage.get("tokens_used", 0), "usd": usage.get("usd", 0),
        })
        del self.decisions[:-3]

    def exchange(self, kind, token=""):
        start = perf_counter()
        actor = "bangboo" if kind == "buy" else ACTIONS[kind][1]
        sources = self.inventory.evidence_for(kind, self)
        before = self.inventory.revision
        try:
            text = self.inventory.apply(kind, self, token)
        except ValueError:
            self._trace(actor, kind, "none", "条件已变化或未满足", check=(perf_counter() - start) * 1000)
            raise
        done = kind == "buy" or self.inventory.revision != before
        receipt = (f"coffee:{self.inventory.coffee}" if kind == "buy" else
                   f"instrument:{kind}:{before}" if done else "")
        if done and actor == "herta":
            self.people[actor].memory.mark_used(sources, self.tick)
        self._trace(actor, kind, kind if done else "none", "已办理" if done else "未获授权", sources,
                    used=sources if done else (), receipt=receipt, check=(perf_counter() - start) * 1000)
        self.log("exchange", text, receipt=receipt)
        return text

    def _issue_quests(self):
        # Create one notice stream per session. Midnight only advances NPC routines.
        for event, place, who, name in (("demo", "workshop", "pompom", "奇物演示"),
                                        ("meeting", "bench", "hutao", "海边集合")):
            self.people[who].memory.deliver(
                QuestNotice(event, self.date, 1, self.tick, who, place, name), self.tick)
        self.notice = QuestNotice("demo", self.date, 2, self.tick, "pompom",
                                  self.quests["explore"].stages[1]["place"], "奇物演示")
        self.log("changed", "会场发生变动，工坊发出一封尚未签收的通知。")

    def nearby(self, who):
        return who in self.people and math.dist(self.player.pos, self.people[who].body.pos) <= INTERACT_RANGE

    def interrupt(self, who):
        actor = self.people[who]
        actor.epoch += 1
        if self.encounter and who in self.encounter.pair:
            self.end_encounter("interrupted")
        for pair in list(self.outings):
            if who in pair:
                self._finish_outing(pair, "interrupted")
        if who not in self.seating.occupied:
            actor.body.stop()
        actor.hold = self.tick + 40

    def focus(self, who):
        if who and not self.nearby(who):
            raise ValueError("走近一点再对话")
        if self.chatting:
            self.people[self.chatting].hold = self.tick + 12
        self.chatting = who
        if who:
            self.interrupt(who)
            self.stop(keep_seat=True)
            if not self.people[who].body.seat_height:
                self.people[who].body.face(self.player.pos)
            if not self.player.seat_height:
                self.player.face(self.people[who].body.pos)

    def stop(self, *, keep_seat=False):
        self.controls = (0., 0., False)
        self.destination = ""
        if not keep_seat:
            self.seating.leave("player", self.player)
        if not keep_seat or "player" not in self.seating.occupied:
            self.player.stop()

    def sit(self, target=""):
        if self.chatting:
            raise ValueError("先结束交谈再变换座位")
        if "player" in self.seating.occupied:
            self.stop()
            return
        seat = self.seating.nearest(self.player, target=target)
        if not seat:
            raise ValueError("这个座位暂时不能使用")
        self.stop()
        self.seating.reserve("player", self.player, seat)
        if self.companion and not self.companion.destination:
            self.seating.companion(self.people[self.companion.agent_id], seat)

    def move(self, dx, dz, sprint):
        if not (math.isfinite(dx) and math.isfinite(dz) and abs(dx) <= 1 and abs(dz) <= 1):
            raise ValueError("无效方向")
        if dx or dz:
            if self.chatting:
                self.focus("")
            if self.destination or "player" in self.seating.occupied:
                self.stop()
        elif not self.destination and "player" not in self.seating.occupied:
            self.player.stop()
        self.controls = (dx, dz, sprint)

    def navigate(self, target):
        if target not in self.map.points and target not in self.people:
            raise ValueError("未知目的地")
        if self.chatting:
            self.focus("")
        self.stop()
        self.destination = target
        if target in self.seating.occupied:
            self.seating.leave(target, self.people[target].body)
            self.people[target].hold = self.tick + 45
        if "player" not in self.seating.occupied:
            self._route_player()

    def _route_player(self):
        if not self.destination:
            return
        if self.destination in self.people:
            if self.destination in self.seating.occupied:
                # Leave the access cell free until the resident is back on the street.
                self.player.stop()
                return
            if self.nearby(self.destination):
                self.interrupt(self.destination)
                self.stop()
                return
            goal = self.people[self.destination].body.cell
        else:
            goal = self.map.points[self.destination]
        self.player.plan(goal)
        if not self.player.steps:
            self.stop()

    def _player_tick(self, dt):
        dx, dz, sprint = self.controls
        if self.chatting:
            self.player.moving = False
        elif "player" in self.seating.occupied:
            self.seating.advance("player", self.player, dt, self.tick)
        elif dx or dz:
            self.player.manual(dx, dz, dt * (PLAYER_SPRINT_SPEED if sprint else PLAYER_SPEED))
        elif self.destination:
            if self.motion_tick % (4 * MOTION_STEPS) == 0 or not self.player.steps:
                self._route_player()
            if self.destination:
                # Fast travel follows the complete path. A guide uses a walking pace.
                speed = 3.2 if self.companion else 12.
                self.player.advance(dt * speed)
                if self.destination in self.people and self.nearby(self.destination):
                    who = self.destination
                    self.stop()
                    self.interrupt(who)
                elif not self.player.steps and self.destination in self.map.points:
                    self.stop()
        else:
            self.player.moving = False

    def deliver(self):
        actor = self.people["pompom"]
        if not actor.memory.deliver(self.notice, self.tick):
            return "这封通知已经签收过了。"
        self.delivered = True
        quest = self.quests["explore"]
        self.pending_correction = quest.index == 1 and not quest.confirmed(self)
        self.log("delivered", "帕姆刚签收了工坊的通知。", receipt=self.notice.id)
        return self._remind() or "通知送达。回联络站询问帕姆。"

    def _remind(self):
        if not self.pending_correction or self.corrected or not self.nearby("pompom"):
            return ""
        quest = self.quests["explore"]
        if quest.index != 1:
            self.pending_correction = False
            return ""
        self.pending_correction = False
        self.corrected = True
        if self.destination == quest.hint_place:
            self.stop()
        quest.hint_place = self.notice.destination
        quest.handoff = self.notice.id
        text = f"等一下！刚收到新通知，演示改到{self.map.name(quest.hint_place)}了帕！"
        self.people["pompom"].say(text, self.tick)
        self.people["pompom"].memory.mark_used([self.notice.id], self.tick)
        self.log("correction", text, receipt=self.notice.id)
        return text

    def talk(self, who: str, message: str):
        message = message.strip()
        if not self.nearby(who) or not message or len(message) > 300:
            raise ValueError("请靠近居民，输入 1 到 300 字")
        actor = self.people[who]
        self.interrupt(who)
        if not actor.body.seat_height:
            actor.body.face(self.player.pos)
        if not self.player.seat_height:
            self.player.face(actor.body.pos)
        if who == "pompom":
            self._remind()
        memory = actor.memory
        if who == "bangboo":
            return self._local_reply(actor, "嗯呢！冰美式 30 币。点确认购买才会扣款。")
        if who == "herta":
            started = perf_counter()
            offer = self.inventory.negotiate(self, message)
            if offer:
                return self._negotiate(actor, message, offer, (perf_counter() - started) * 1000)
        site = self.map.near(actor.body.pos, 4)
        activity = actor.activity
        if actor.leisure.active and any(term in message for term in ("打算", "接下来", "计划", "想去哪", "为什么去")):
            activity += actor.leisure.describe(self, actor)
        trust = memory.trust()
        ctx = HarborTurn(agent_id=who, player_message=message, tick=self.tick, day=self.date,
                          game_time=self.stamp, location_label=self.map.label(site) if site else "风帆港街巷",
                          scheduled_activity=activity, energy=actor.day.needs.energy,
                          known_agents=[a for a in RESIDENTS if a != who],
                          affinity=26 + 15 * bool(trust), adaptive=memory.adaptive, hybrid=memory.hybrid,
                          equipment=self.inventory.brief(self, who) if memory.adaptive else "",
                          escort_active=bool(self.inventory.escort_id),
                          allowed_actions=["none", "point_at", "follow_player"])
        if memory.adaptive:
            ctx.repeat_nag_count = actor.requests.repeat(
                self.brain.build_gate_ctx(ctx), self.tick, [key for ids in trust.values() for key in ids])
        elif ctx.escort_active:
            ctx.allowed_actions.remove("follow_player")
        result = self.brain.respond(ctx, memory)
        intent = result.intent
        if intent.action == "follow_player":
            self.follow(who, intent.target)
        sources = [m["id"] for m in result.inspector["retrieved_memories"]]
        used = []
        if not result.usage["degraded"]:
            relevant = [key for key in sources if (n := memory.notices.get(key) or memory.relays.get(key))
                        and (n.title in message or n.title in intent.speech or n.destination == intent.target)]
            if memory.hybrid:
                # Even a reply without a retrieved chapter can quote its resident background.
                # These are dependencies for revocation, not evidence of use or reinforcement.
                relevant.extend(ctx.core_ids)
                relevant.extend(m.mem_id for m in ctx.evidence if m.source_type == "LORE")
            # A remembered conversation may itself quote a dispatch. Invalidate the
            # answer in the chat window if that underlying version later expires.
            for item in memory.items:
                if item.mem_id in sources:
                    relevant.extend(t[8:] for t in item.topic_tags if t.startswith("depends:"))
            if memory.adaptive and not result.blocked_action:
                used = list(used_evidence(ctx, intent, memory))
                memory.mark_used(used, self.tick)
                relevant.extend(m.mem_id for m in ctx.evidence if "commitment" in m.topic_tags
                                and m.mem_id in used)
                if intent.action == "follow_player" and self.walk_key:
                    relevant.append(self.walk_key)
            memory.record_chat(message, intent.speech, self.tick, self.stamp, relevant, result.scratchpad_applied)
        actor.say(intent.speech, self.tick)
        status = SampleStatus.AGENT_INVALID_ACTION if result.blocked_action else SampleStatus.COMPLETED
        if result.usage["degraded"]:
            status = SampleStatus.AGENT_VALIDATION_FAILED
        reason = ("模型降级" if result.usage["degraded"] else
                  "身份记忆纠正" if result.inspector.get("identity_fallback") else ctx.grounding
                  or (result.blocked_action or {}).get("reason") or result.gate["reason"])
        self._trace(who, result.gate["ctx"].get("walk") or "chat", intent.action, reason, sources,
                    used=used, usage=result.usage, read=ctx.read_ms, check=ctx.check_ms,
                    matches=result.inspector["retrieved_memories"], core_ids=ctx.core_ids,
                    repeats=ctx.repeat_nag_count, receipt=self.walk_key if intent.action == "follow_player" else "")
        self.log("chat", f"你和{actor.name}说了几句。", who=who, status=status.value)
        return {"speaker": who, "speech": intent.speech, "action": intent.action,
                "target": intent.target, "provider": self.client.provider, "status": status.value,
                "degraded": result.usage["degraded"],
                "model": result.usage.get("model", "") if not result.usage["degraded"] else "",
                "latency_ms": result.usage["latency_ms"], "tokens": result.usage["tokens_used"],
                "sources": sources,
                "blocked": [m["reason"] for m in result.inspector["blocked_memories"]]}

    def _negotiate(self, actor, message, offer, read_ms):
        """Player-facing decision is still valid if wording times out or the budget runs out."""
        terms = speech = offer["text"]
        memory, usage = actor.memory, {}
        if not offer["history"] and not self.client.config.is_mock and self.brain.condition.use_llm:
            card = world_data.characters()[actor.id]
            payload = OfferPrompt(agent_id=actor.id, agent_name=actor.name, player_message=message,
                                  persona_style=card["persona_core"]["speaking_style"],
                                  player_identity=player_identity(memory, actor.id, "player"),
                                  terms=terms, reason=offer["reason"], repeat=offer["nag"],
                                  allowed_actions=["none"])
            try:
                intent, usage = self.client.complete(payload, kind="chat")
            except BudgetExceeded:
                usage = {"degraded": True}
            if not usage.get("degraded"):
                speech = offer_speech(intent, terms)
        start = perf_counter()
        sources = offer["sources"]
        visible = {m.mem_id for m in memory.visible("player")[0]}
        used = [key for key in sources if key in visible]
        memory.mark_used(used, self.tick)
        deps = list(used)
        if not offer["history"]:
            key = f"proposal:{self.inventory.revision}:{actor.epoch}"
            if not offer["nag"] or not self.last_proposal:
                memory.add("当时只谈过条件，未办理手续。答复为「" + terms + "」", "WITNESS",
                           self.tick, self.stamp, private_with_player=True, topic_tags=["instrument", "proposal"],
                           mem_id=key, event_id=key, event_day=self.date)
                self.last_proposal = key
            deps.append(self.last_proposal)
        memory.story_cursor = None
        memory.remember_exchange(message, speech, evidence=deps)
        memory.scratchpad.last_chat_day = self.date
        self._trace(actor.id, offer["requested"], "none", offer["reason"], sources, used=used,
                    usage=usage, candidates=offer["allowed"], repeats=offer["nag"], read=read_ms,
                    check=(perf_counter() - start) * 1000)
        reply = self._local_reply(actor, speech)
        reply.update(sources=sources, suggested=offer["preferred"],
                     latency_ms=usage.get("latency_ms", 0), tokens=usage.get("tokens_used", 0))
        if not offer["history"]:
            reply["allowed"] = offer["allowed"]
        if speech != terms:
            reply.update(provider=self.client.provider, model=usage.get("model", ""))
        if usage.get("degraded"):
            reply.update(degraded=True, status=SampleStatus.AGENT_VALIDATION_FAILED.value)
        return reply

    def _local_reply(self, actor, text):
        actor.say(text, self.tick)
        return {"speaker": actor.id, "speech": text, "target": "", "action": "none",
                "status": SampleStatus.COMPLETED.value, "provider": "scripted", "sources": [], "blocked": []}

    def follow(self, who, target, *, equipment=False):
        if not self.nearby(who) or (target != "player" and target not in self.map.points):
            raise ValueError("同行需要当面邀请和有效目的地")
        if self.inventory.escort_id:
            raise ValueError("正在陪测，请先明确结束这趟同行。")
        if self.companion:
            self.end_walk("上一段同行已结束。")
        # The harbor is much larger than the original island. Keep a finite five-minute lease.
        self.companion = Companion(who, "" if target == "player" else target, remaining_ticks=1500)
        actor = self.people[who]
        # The survey owns a single commitment covering both the walk and the measurement.
        if actor.memory.adaptive and not equipment:
            self.walk_count += 1
            self.walk_key = f"walk:{who}:{self.tick}:{self.walk_count}"
            destination = "一起散步" if target == "player" else "前往" + self.map.name(target)
            actor.memory.commitment(self.walk_key, f"约好与联络官{destination}，还没结束。",
                                    self.tick, self.stamp, place=self.companion.destination)
        self.seating.leave(who, self.people[who].body)
        self.people[who].body.stop()
        if target == "player" and "player" in self.seating.occupied:
            self.seating.companion(self.people[who], self.seating.occupied["player"].seat)
        self.log("follow", f"{world_data.display_name(who)}接受了同行邀请。")

    def end_walk(self, reason="已结束同行。", *, arrived=False):
        if self.companion:
            person = self.people[self.companion.agent_id]
            # A later invitation after a completed or cancelled walk is a new request.
            person.requests.attempts.pop(self.companion.destination or "player", None)
            person.body.stop()
            person.hold = self.tick + 25
            if self.walk_key:
                person.memory.resolve_commitment(self.walk_key, reason, self.tick, self.stamp,
                                                place=self.companion.destination if arrived else "")
                self._trace(person.id, "follow_player", "arrived" if arrived else "end_walk", reason,
                            receipt=self.walk_key)
                self.walk_key = ""
            if self.inventory.escort_id:
                receipt = self.inventory.escort_id
                self.inventory.end_escort(self, arrived)
                self._trace(person.id, "escort", "measure" if self.inventory.result else "end_walk",
                            "已完成陪测" if self.inventory.result else "陪测终止", receipt=receipt)
            self.log("walk_end", reason)
            self.companion = None

    def _companion_tick(self, person):
        c = self.companion
        gap = math.dist(self.player.pos, person.body.pos)
        goal = self.map.points[c.destination] if c.destination else self.player.cell
        if not c.destination and self.player.dock is not None:
            # Keep the player's exit free if a stranger occupies the adjacent chair.
            goal = self.map.neighbor(self.player.dock, 2)
            gap = math.dist(goal, person.body.pos)
        done = math.dist(goal, person.body.pos) <= .7 or person.body.occupied_arrival(goal)
        mode = c.next_step(gap, done, math.dist(self.player.pos, goal))
        if mode == "expired":
            self.end_walk("等候超时，同行结束。")
        elif mode == "arrived":
            text = f"我们一起到过{self.map.name(c.destination)}。"
            person.memory.add(text, "WITNESS", self.tick, self.stamp, private_with_player=True,
                              topic_tags=["shared_walk"], event_id=f"walk:{self.tick}", event_day=self.date,
                              event_location=c.destination)
            person.say(text, self.tick)
            self.end_walk(text, arrived=True)
        elif mode == "wait" or (mode == "follow" and gap <= 1.8):
            person.body.stop()
            person.activity = "等你" if mode == "wait" else "陪在你身边"
        else:
            person.activity = "带你去" + self.map.name(c.destination) if c.destination else "跟着你"
            if not person.body.steps or c.destination or self.tick % 4 == 0:
                person.body.plan(goal)
            person.body.advance(4.1 * STEP)

    def end_encounter(self, reason):
        if not self.encounter:
            return
        pair = self.encounter.pair
        self.cooldowns[tuple(sorted(pair))] = self.tick + (1500 if self.live_social else 450)
        for key in pair:
            actor = self.people[key]
            actor.body.stop()
            actor.activity = "准备回到日程"
            if reason == "interrupted":
                actor.speech = ""
        self.log("encounter_end", "街头会话结束。", pair=pair, reason=reason)
        if reason == "finished" and self.encounter.agreed and self.encounter.proposed:
            site = self.encounter.proposed
            # A player's appointment or a pressing need can still interrupt this plan.
            plan = Plan(site, "等待朋友", "共同邀约", self.tick + 1050)
            self.outings[pair] = plan
            for key in pair:
                self.people[key].day.insert(plan)
            guests = "和".join(self.people[k].name for k in pair)
            self.log("outing_plan", f"{guests}约好去{self.map.name(site)}。", pair=pair, site=site)
        self.encounter = None
        self.next_invite = self.tick + 75

    def _finish_outing(self, pair, reason):
        plan = self.outings.pop(pair)
        # Long walks outlast a conversation's cooldown. Avoid another invitation at arrival.
        self.cooldowns[tuple(sorted(pair))] = self.tick + (1500 if self.live_social else 900)
        site = plan.place
        names = "和".join(self.people[k].name for k in pair)
        for key, other in (pair, pair[::-1]):
            actor = self.people[key]
            if actor.day.inserted is plan:
                actor.day.inserted = None
                actor.body.stop()
            if reason == "arrived":
                actor.hold = self.tick + 42
                actor.memory.add(f"我和{self.people[other].name}一起到过{self.map.name(site)}。",
                                 "WITNESS", self.tick, self.stamp, event_id=f"outing:{self.tick}:{key}",
                                 event_day=self.date, event_location=site, topic_tags=["resident_outing"])
        message = (f"{names}一起到了{self.map.name(site)}。" if reason == "arrived"
                   else f"{names}的同行计划暂停了。")
        self.log("outing_end", message, pair=pair, site=site, reason=reason)

    def _check_outings(self, contact, partner):
        for pair, plan in list(self.outings.items()):
            if self.tick >= plan.until:
                self._finish_outing(pair, "timeout")
            elif any(k in (self.chatting, partner, contact) or self.people[k].day.inserted is not plan
                     for k in pair):
                self._finish_outing(pair, "interrupted")
            elif all(math.dist(self.people[k].body.pos, self.map.points[plan.place]) <= 2.5 for k in pair):
                self._finish_outing(pair, "arrived")

    def _social_tick(self):
        if self.encounter:
            prior = self.encounter.lines
            reason = self.encounter.step(self.people, self.tick, STEP, self.stamp, defer=self.live_social)
            if reason:
                self.end_encounter(reason)
            elif self.encounter.lines > prior:
                speaker = self.people[self.encounter.pair[prior]]
                self.log("street", f"{speaker.name} · {speaker.speech}", pair=self.encounter.pair)
            return
        if self.tick < self.next_invite or not self.allow_encounters:
            return
        candidates = []
        for i, who in enumerate(RESIDENTS):
            a = self.people[who]
            if a.busy or a.day.needs.energy < 20:
                continue
            for other in RESIDENTS[i+1:]:
                b = self.people[other]
                if (b.busy or b.day.needs.energy < 20
                        or self.cooldowns.get(tuple(sorted((who, other))), 0) > self.tick):
                    continue
                path = self.map.route(a.body.cell, b.body.cell)
                if path and len(path) < 180:
                    near = min(math.dist(p.body.pos, self.player.pos) for p in (a, b)) if self.live_social else 0
                    candidates.append((len(path) + min(a.day.needs.social, b.day.needs.social) + near, who, other))
        if candidates:
            _, first, second = min(candidates)
            self.encounter = Encounter.invite(self.people[first], self.people[second], self.tick)
            self.log("invite", f"{world_data.display_name(first)}约{world_data.display_name(second)}见面。")
        self.next_invite = self.tick + 30

    def _standing_goal(self, body, place, reserved):
        spots = self.map.standing_spots(place)
        # Keep a previous reservation during the trip and after arrival.
        previous = body.steps[-1] if body.steps else body.cell
        candidates = (previous, *spots) if previous in spots else spots
        for cell in candidates:
            if (cell in surface().cells and cell not in reserved
                    and all(math.dist(surface().at(cell), p.pos) >= CLEARANCE for p in body.peers)):
                reserved.add(cell)
                return cell
        return None

    def _residents_tick(self):
        partner = self.companion.agent_id if self.companion else ""
        contact = self.quest.current.get("npc")
        self._check_outings(contact, partner)
        going_out = {k for pair in self.outings for k in pair}
        for person in self.people.values():
            person.busy = (person.id in ("bangboo", self.chatting, partner, contact)
                           or person.id in going_out or self.tick < person.hold
                           or person.id in self.seating.occupied)
        self._social_tick()
        pair = self.encounter.pair if self.encounter else ()
        reserved = set()
        for who in RESIDENTS:
            person = self.people[who]
            body = person.body
            person.leisure.observe(self, person)
            if who == self.chatting:
                body.moving = False
                person.activity = "和你交谈"
                continue
            reservation = self.seating.occupied.get(who)
            at = reservation.seat.zone if body.seat_height else self.map.near(body.pos)
            person.day.needs.update(STEP, at, POSTS[who][0], POSTS[who][2],
                                    any(other.id != who and math.dist(other.body.pos, body.pos) < 3
                                        for other in self.people.values()))
            if self.tick % 10 == 0:
                site = self.map.near(self.player.pos)
                if site and site not in person.witnessed and math.dist(self.player.pos, body.pos) <= WITNESS_RANGE:
                    person.witnessed.add(site)
                    person.memory.add(f"我曾在{self.map.name(site)}附近见到联络官。", "WITNESS",
                                      self.tick, self.stamp, event_id=f"sighting:{self.date}:{site}",
                                      event_day=self.date, event_location=site)
            if reservation:
                if reservation.with_player:
                    player_seat = self.seating.occupied.get("player")
                    if (not player_seat or who != partner or player_seat.phase in ("rise", "exit")
                            or player_seat.seat.id[:-1] != reservation.seat.id[:-1]):
                        self.seating.leave(who, body)
                    elif self.companion.next_step(math.dist(body.pos, self.player.pos), False, 0.) == "expired":
                        self.end_walk("同行结束。")
                        self.seating.leave(who, body)
                elif (who in (partner, contact, self.destination) or person.day.inserted
                      or person.day.target(self.minute, self.tick).place != reservation.seat.zone):
                    self.seating.leave(who, body)
                if who in self.seating.occupied:
                    self.seating.advance(who, body, STEP, self.tick)
                    self.seating.shared_rest(self, person)
                    person.activity = ("坐在" + reservation.seat.label + "上休息" if body.seat_height
                                       else "起身离开" if reservation.phase in ("exit", "rise") else "去坐一会儿")
                    continue
            if who in pair:
                continue
            if who == partner:
                self._companion_tick(person)
            elif self.tick < person.hold:
                body.stop()
                person.activity = "稍作停留"
            else:
                plan = person.day.target(self.minute, self.tick)
                if who == contact:
                    plan = Plan(POSTS[who][0], "等你办理委托", "预约")
                else:
                    plan = person.leisure.select(self, person, plan)
                goal = self._standing_goal(body, plan.place, reserved)
                if goal is None:
                    body.stop()
                    person.activity = "等候空位"
                elif body.cell != goal or body.steps:
                    body.plan(goal)
                    body.advance(2.4 * STEP)
                    person.activity = "前往" + self.map.name(plan.place)
                else:
                    body.stop()
                    person.activity = plan.activity
                    if (plan.place in ("bench", "cafe") and who not in (contact, self.destination)
                            and not person.day.inserted and not person.leisure.active
                            and self.tick >= self.seating.cooldown.get(who, 25)):
                        seat = self.seating.nearest(body, zone=plan.place)
                        if seat:
                            self.seating.reserve(who, body, seat)

    def motion_step(self):
        """The server substeps only the player, keeping NPC and clock semantics intact."""
        if (self.motion_tick + 1) % MOTION_STEPS == 0:
            self.step(substep=True)
            return True
        self.motion_tick += 1
        self._player_tick(MOTION_STEP)
        return False

    def step(self, *, substep=False):
        last_day = self.date
        self.motion_tick += 1 if substep else MOTION_STEPS
        self.tick += 1
        if self.date != last_day:
            for actor in self.people.values():
                actor.memory.day = self.date
                actor.witnessed.clear()
            self.inventory.rollover(self)
        self._player_tick(MOTION_STEP if substep else STEP)
        self._residents_tick()
        self._remind()

    def interact(self):
        who = self.quest.current.get("npc")
        value = self.quest.interact(self)
        # The result is a real appointment. Do not immediately wander away.
        if who:
            self.people[who].day.insert(Plan(POSTS[who][0], "整理刚才的委托", "完成交谈", self.tick + 75))
        self.log("quest", value, quest=self.active, stage=self.quest.index)
        return value

    def player_view(self):
        running = self.player.moving and (self.controls[2] or bool(self.destination and not self.companion))
        return {**self.player.view(), "running": running}

    def view(self):
        residents = [p.view(self.tick) for p in self.people.values()]
        partner = self.companion
        nearest = sorted((p.id for p in self.people.values() if self.nearby(p.id)),
                         key=lambda w: math.dist(self.people[w].body.pos, self.player.pos))
        return {"tick": self.tick, "motion_tick": self.motion_tick, "clock": self.stamp, "day": self.date,
                "player": self.player_view(),
                "metres": round(self.player.distance), "people": residents,
                "nearest": nearest, "here": self.map.near(self.player.pos), "destination": self.destination,
                "route": list(self.player.steps)[::2], "rest": self.seating.view(self.player),
                "quest": self.quest.view(self),
                "quests": [{"id": k, "title": v, "done": k in self.completed} for k, v in TITLES.items()],
                "log": self.events[-6:], "inventory": self.inventory.view(self),
                "decisions": list(self.decisions),
                "companion": None if not partner else {"id": partner.agent_id, "target": partner.destination,
                                                       "waiting": partner.waiting},
                "social": self.encounter.state if self.encounter else "", "chat": self.chatting,
                "delivered": self.delivered, "provider": self.client.provider, "ranker": self.ranker,
                **({"embedding": "dense" if embedding.get_encoder() is not None else "sparse"}
                   if self.ranker == "hybrid" else {})}
