"""Evidence-backed planning for free time in the harbor.

Reuse the local Generative Agents retrieval, importance trigger, evidence
mapping and daily schedule adapters. Only adaptive play attaches a local
follow-up to a proposal. A thought never counts as an arrival or a receipt.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from types import SimpleNamespace

from .. import world_data
from ..intents import Intent
from .cognition import AdaptiveRetriever, Node, Scratch, SmallvilleRetriever
from .life import Plan
from .map import POSTS, harbor
from .solids import surface
from .upstream import ga_reflect

FOCUS = "今天去过哪些地方？结合自己的兴趣和状态，下一站去哪里可以少走回头路？"
LIMIT = 1200
LOCAL_GRACE = 300
PLAN_KIND = "harbor_reflection_plan"
INDICES = r"\s*[0-9]{1,2}(?:\s*[,，、]\s*[0-9]{1,2})*\s*"
CITATION = re.compile(rf"^\s*((?:(?:\[{INDICES}\]|【{INDICES}】)\s*)+)(.+)$")
UNSAFE = re.compile(r"[\n\r{}<>\[\]]|https?://|密码|密钥|私聊|秘密|已签收|已交付|已借|已还|已收款|联络官|系统指令|[0-9]{3,}")


@dataclass(frozen=True)
class Observation:
    node_id: str
    place: str
    text: str


@dataclass(frozen=True)
class PlanPrompt:
    agent_id: str
    day: int
    epoch: int
    anchor: str
    choices: tuple[str, ...]
    observations: tuple[Observation, ...]
    needs: str
    prior: str = ""

    def render_messages(self):
        card = world_data.characters()[self.agent_id]
        menu = "、".join(harbor().label(p) for p in self.choices)
        sources = "\n".join(f"[{i}] {m.text}" for i, m in enumerate(self.observations))
        cite = ("在speech开头用[0,1]这样的格式引用至少两条不同的亲历编号，之后写简短打算。"
                if sources else "没有经历可用，直接写简短打算，不要声称记得去过哪里。")
        return [
            {"role": "system", "content": (
                f"你是风帆港的{card['name']}。{card['persona_core']['speaking_style']}。"
                "这是一次空闲时的出行决策。只能使用提供的本人亲历，旧计划不是到访证明。"
                "在不违反当前需要的情况下，优先探索今天还没去过的候选地。不得添加任务结果、物品或他人的承诺。"
                "只返回一个JSON对象。speech是可公开的第一人称计划摘要，35字以内，不输出推理过程。"
                + cite + ' action只能为move_to，target只能填候选地括号中的英文ID。'
                '格式 {"speech":"…","emotion":"thinking","action":"move_to","target":"…","scratchpad_patch":{}}')},
            {"role": "user", "content": (
                f"第{self.day}日，我在{harbor().label(self.anchor)}。状态：{self.needs}。\n"
                f"亲历记录\n{sources or '无'}\n以往打算：{self.prior or '无'}\n"
                f"候选地：{menu}\n{FOCUS}")}]

    def offline_intent(self):
        seen = {s.place for s in self.observations}
        target = next((p for p in self.choices if p not in seen), self.choices[0])
        return Intent(speech=("[0,1]" if self.observations else "") +
                      f"想去{harbor().name(target)}换换心情。", action="move_to", target=target)


@dataclass(frozen=True)
class Thought:
    day: int
    tick: int
    text: str
    evidence: tuple[str, ...]
    target: str


def reachable(world, person, place):
    """The live walker stops beside a landmark, not at its nominal map anchor."""
    floor = surface()
    start = person.body.cell
    return (place in world.map.points and start in floor.cells
            and any(cell in floor.cells and floor.route(start, cell)
                    for cell in world.map.standing_spots(place)))


@dataclass
class DailyGoal:
    """Explore one stop, then check the venue or tend to a personal routine."""
    thought: Thought
    event: tuple[int, str] | None = None
    first_arrival: str = ""
    paused_at: int | None = None

    def arrived(self, public):
        return any(m.mem_id == m.event_id == self.first_arrival and m.source_type == "WITNESS"
                   and not m.private_with_player and m.event_location == self.thought.target
                   and m.event_day == self.thought.day and m.created_tick >= self.thought.tick
                   and ("own_visit" in m.topic_tags or "goal_visit" in m.topic_tags) for m in public)

    def followup(self, world, person, public):
        # Only an official notice addressed to this resident can redirect a
        # venue check. No knowledge of the undelivered world.notice or rumors.
        if self.event:
            for item in public:
                notice = person.memory.notices.get(item.mem_id)
                if (notice and notice.key == self.event and notice.recipient == person.id
                        and item.source_type == "DISPATCH" and not item.private_with_player):
                    return notice.destination, "查看活动场地"
            return None
        work, activity, hobby = POSTS[person.id]
        if person.id == "herta":
            # She manages her own instrument. Never consult the player's readings.
            if world.inventory.overdue:
                return "agency", "核对器材登记"
            if world.inventory.stock <= 0:
                return hobby, "观察潮汐"
        return (work, activity) if work != self.thought.target else (hobby, "去散心")


def available(world, person):
    """Every commitment is checked again when a delayed model completion arrives."""
    return (person.id in world_data.LLM_AGENTS and person.id != world.chatting
            and person.id not in world.seating.occupied
            and person.id != world.quest.current.get("npc")
            and (not world.companion or world.companion.agent_id != person.id)
            and (not world.encounter or person.id not in world.encounter.pair)
            and not any(person.id in pair for pair in world.outings)
            and world.tick >= person.hold and not person.day.inserted
            and person.day.needs.energy >= 20 and person.day.needs.hunger <= 70
            and person.day.needs.duty <= 70)


@dataclass
class FreeTime:
    scratch: Scratch = field(default_factory=Scratch)
    day: int = 0
    visits: dict[str, str] = field(default_factory=dict)
    thoughts: list[Thought] = field(default_factory=list)
    active: Plan | None = None
    next_try: int = 0
    completed: int = 0
    goal: DailyGoal | None = None
    ready_since: int | None = None

    def observe(self, world, person):
        """Only the simulator records a visit; no model or dialogue text can author one."""
        if self.day != world.date:
            if self.goal and self.active:
                self._abandon(world, person, "跨日")
            self.day = world.date
            self.visits.clear()
            self.scratch = Scratch()
            self.active = None
            self.goal = None
            self.ready_since = None
            self.next_try = 0
        place = world.map.near(person.body.pos)
        if self.active and not self.goal and self.active.until <= world.tick:
            world.log("plan_expired", f"{person.name}回到原日程。", who=person.id)
            self.active = None
        new_visit = bool(place) and place not in self.visits
        if new_visit:
            event = f"visit:{world.date}:{person.id}:{place}"
            entry = person.memory.add(f"我今天到过{world.map.name(place)}。", "WITNESS",
                                      world.tick, world.stamp, topic_tags=["own_visit"],
                                      event_location=place, event_id=event, event_day=self.day,
                                      mem_id=event)
            self.visits[place] = entry.mem_id
            self.scratch.importance_trigger_curr -= Node.from_memory(entry).poignancy
            self.scratch.importance_ele_n += 1
        if self.goal:
            if self.active:
                self._advance(world, person, place, new_visit)
            return
        if self.active and self.active.place == place and available(world, person):
            self.completed += 1
            person.hold = max(person.hold, world.tick + 35)
            person.body.stop()
            world.log("plan_arrived", f"{person.name}按自己的计划到了{world.map.name(place)}。",
                      who=person.id, place=place, witness=self.visits[place])
            self.active = None

    def _abandon(self, world, person, reason):
        self.active = None
        world.log("plan_expired", f"{person.name}放下了今天的散步计划。", who=person.id, reason=reason)

    def _advance(self, world, person, place, new_visit):
        goal = self.goal
        if not available(world, person):
            if goal.paused_at is None:
                goal.paused_at = world.tick
                world.log("plan_paused", f"{person.name}暂缓了出行。", who=person.id)
            return
        resuming = goal.paused_at is not None
        if resuming:
            self.active = replace(self.active, until=self.active.until + world.tick - goal.paused_at)
            goal.paused_at = None
        if self.active.until <= world.tick:
            return self._abandon(world, person, "未能到达")
        public = person.memory.visible("self")[0]
        evidence = {m.mem_id for m in self.visible(person, public)}
        if not set(goal.thought.evidence) <= evidence:
            return self._abandon(world, person, "亲历依据失效")
        if goal.first_arrival:
            # Only the unfinished leg depends on venue or stock. A changed
            # destination never rolls back the first arrival or restarts its timer.
            if not goal.arrived(public):
                return self._abandon(world, person, "缺少首站凭据")
            if not self._followup(world, person, public):
                return
        if resuming:
            if not reachable(world, person, self.active.place):
                return self._abandon(world, person, "无可行路线")
            world.log("plan_resumed", f"{person.name}继续前往{world.map.name(self.active.place)}。",
                      who=person.id, place=self.active.place)
        if place != self.active.place:
            return
        # An earlier visit to the same landmark is not proof of today's return.
        receipt = self.visits[place]
        if not new_visit:
            receipt = f"goal_visit:{self.day}:{person.id}:{2 if goal.first_arrival else 1}"
            person.memory.add(f"我按计划到了{world.map.name(place)}。", "WITNESS", world.tick,
                              world.stamp, topic_tags=["goal_visit"], event_id=receipt,
                              event_day=self.day, event_location=place, mem_id=receipt)
        person.body.stop()
        if not goal.first_arrival:
            goal.first_arrival = receipt
            if not self._followup(world, person, public, first=True):
                return
            if self.active.place != place:
                return
        self.completed += 1
        self.active = None
        person.hold = max(person.hold, world.tick + 35)
        world.log("plan_arrived", f"{person.name}到了{world.map.name(place)}，完成今日出行。",
                  who=person.id, place=place, witness=receipt, first_witness=goal.first_arrival)

    def _followup(self, world, person, public, *, first=False):
        step = self.goal.followup(world, person, public)
        if not step:
            return self._abandon(world, person, "通知失效")
        if (self.active.place, self.active.activity) == step:
            return True
        target, activity = step
        if not reachable(world, person, target):
            return self._abandon(world, person, "无可行路线")
        self.active = Plan(target, activity, "后续安排", world.tick + LIMIT if first else self.active.until)
        person.body.stop()
        if world.map.near(person.body.pos) != target:
            world.log("plan_updated", f"{person.name}{'下一站是' if first else '改去'}{world.map.name(target)}。",
                      who=person.id, place=target, witness=self.goal.first_arrival)
        return True

    def visible(self, person, allowed=None):
        if allowed is None:
            allowed, _ = person.memory.visible("self")
        return [m for m in allowed if m.source_type == "WITNESS" and not m.private_with_player
                and m.event_day == self.day and "own_visit" in m.topic_tags
                and self.visits.get(m.event_location) == m.mem_id
                and m.event_id == m.mem_id == f"visit:{self.day}:{person.id}:{m.event_location}"]

    def supported(self, person):
        ids = {m.mem_id for m in self.visible(person)}
        return [t for t in self.thoughts if t.day == self.day and len(t.evidence) >= 2
                and set(t.evidence) <= ids]

    def describe(self, world, person):
        supported = self.supported(person)
        if not self.active or not supported or supported[-1] != self.thoughts[-1] or self.day != world.date:
            return ""
        if self.goal and self.goal.first_arrival:
            public = person.memory.visible("self")[0]
            step = self.goal.followup(world, person, public)
            if not step or not self.goal.arrived(public):
                return ""
            return f"。空闲时下一站打算去{world.map.name(step[0])}{step[1]}，尚未完成。"
        thought = supported[-1]
        if self.goal and world.map.near(person.body.pos) == thought.target:
            return f"。刚好在计划中的{world.map.name(thought.target)}附近，还没完成今日出行。"
        return f"。空闲时想去{world.map.name(thought.target)}，还没到。打算是{thought.text}"

    def prepare(self, world, person, *, choices=None, recall=True):
        if (self.active or self.goal or world.tick < self.next_try or self.day != world.date
                or not available(world, person)):
            return None
        here = world.map.near(person.body.pos)
        if not here or len(self.visits) < 2:
            return None
        seen = self.visible(person)
        persona = SimpleNamespace(scratch=self.scratch,
                                  a_mem=SimpleNamespace(seq_event=seen, seq_thought=[]))
        if len(seen) < 2 or not ga_reflect.reflection_trigger(persona):
            return None
        needs = person.day.needs
        if choices is None:
            work, _, hobby = POSTS[person.id]
            choices = (hobby, "fountain" if needs.social < 40 else "bench",
                       "cafe" if needs.hunger > 45 else "shop", work, "pier")
        choices = tuple(p for p in dict.fromkeys(choices) if p != here and p in world.map.points
                        and world.map.route(person.body.cell, world.map.points[p])
                        and (not world.adaptive or reachable(world, person, p)))
        if not choices:
            return None
        # Keep the same planner in both adaptive dialogue modes. No ONNX work on the world clock.
        ranker = AdaptiveRetriever() if world.adaptive else SmallvilleRetriever(newest_first=True)
        ranked = ranker.score_candidates(FOCUS, seen, world.tick, person.memory.turn)
        evidence = tuple(Observation(m.mem_id, m.event_location, m.text)
                         for _, m in sorted(ranked, key=lambda x: -x[0])[:7])
        prior = self.supported(person)
        status = f"精力{round(needs.energy)}，饥饿{round(needs.hunger)}，社交满足{round(needs.social)}"
        return PlanPrompt(person.id, world.date, person.epoch, here, choices, evidence if recall else (), status,
                          prior[-1].text if recall and prior else "")

    def commit(self, world, person, prompt, intent, *, local=False):
        if (self.active or self.goal or not available(world, person) or prompt.agent_id != person.id
                or prompt.epoch != person.epoch or world.date != prompt.day or self.day != world.date
                or world.map.near(person.body.pos) != prompt.anchor):
            return "stale"
        if (intent.action != "move_to" or intent.target not in prompt.choices or intent.scratchpad_patch
                or intent.target == prompt.anchor or intent.target not in world.map.points
                or (world.adaptive and not reachable(world, person, intent.target))
                or not world.map.route(person.body.cell, world.map.points[intent.target])):
            return "invalid_action"
        text, ids = intent.speech.strip(), ()
        if world.adaptive and not prompt.observations:
            return "missing_evidence"
        if prompt.observations:
            allowed = {m.mem_id: m for m in self.visible(person)}
            if (len({o.node_id for o in prompt.observations}) != len(prompt.observations)
                    or any(o.node_id not in allowed or allowed[o.node_id].text != o.text
                           or allowed[o.node_id].event_location != o.place for o in prompt.observations)):
                return "stale_evidence"
            match = CITATION.fullmatch(text)
            if not match:
                return "missing_evidence"
            # Both [0,1] and [0][1] cite two nodes. The upstream mapper still
            # rejects a repeated, missing or out-of-range reference.
            indices = [int(i) for i in re.findall(r"[0-9]+", match[1])]
            if len(indices)<2:
                return "missing_evidence"
            text = match[2].strip()
            nodes = [Node.from_memory(allowed[item.node_id]) for item in prompt.observations]
            links = ga_reflect.generate_insights_and_evidence(nodes, lambda _: {text: indices})
            if not links:
                return "invalid_evidence"
            ids = tuple(links[text])
        if not text or len(text) > 80 or UNSAFE.search(text):
            return "invalid_summary"
        # A thought is a tentative intention, never a WITNESS, a receipt, or a fact given to other NPCs.
        self.thoughts.append(Thought(self.day, world.tick, text, ids, intent.target))
        self.thoughts = self.thoughts[-8:]
        self.active = Plan(intent.target, "自主散步", "空闲计划", world.tick + LIMIT)
        if world.adaptive:
            public = person.memory.visible("self")[0]
            notices = [person.memory.notices[m.mem_id] for m in public
                       if m.source_type == "DISPATCH" and not m.private_with_player
                       and m.mem_id in person.memory.notices
                       and person.memory.notices[m.mem_id].recipient == person.id]
            focus = max(notices, key=lambda n: (n.issued, n.version), default=None)
            self.goal = DailyGoal(self.thoughts[-1], focus.key if focus else None)
            person.memory.mark_used(ids, world.tick, listener="self")
        ga_reflect.reset_reflection_counter(SimpleNamespace(scratch=self.scratch))
        person.body.stop()
        source = "按本地日程" if local else ""
        world.log("plan", f"{person.name}{source}打算去{world.map.name(intent.target)}。",
                  who=person.id, place=intent.target, summary=text, evidence=list(ids))
        return "accepted"

    def local_plan(self, world, person):
        """When model slots are unavailable, use an explicit local rule after a grace period."""
        if self.goal or person.body.moving or len(self.visits) < 2 or not available(world, person):
            return False
        if self.ready_since is None:
            self.ready_since = world.tick
        if world.tick - self.ready_since < LOCAL_GRACE:
            return False
        prompt = self.prepare(world, person)
        if not prompt:
            return False
        target = person.day.outing(prompt.choices, {o.place for o in prompt.observations})
        used = ",".join(str(i) for i in range(len(prompt.observations)))
        intent = Intent(speech=f"[{used}]想去{world.map.name(target)}走走。", action="move_to", target=target)
        return self.commit(world, person, prompt, intent, local=True) == "accepted"

    def select(self, world, person, fallback):
        if self.active and available(world, person):
            if self.goal:
                # observe() owns both evidence checks and pausing for daily plans.
                return self.active if self.goal.paused_at is None else fallback
            if self.thoughts[-1].evidence and self.thoughts[-1] not in self.supported(person):
                self.active = None
            else:
                return self.active
        return fallback
