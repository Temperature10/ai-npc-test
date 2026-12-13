"""Schedule one private snapshot at a time. Network workers cannot mutate the world."""
from __future__ import annotations

import asyncio
import math
import time

from ..budget import BudgetExceeded
from ..config import ENCOUNTER_RANGE
from ..llm_client import estimate_tokens
from .exchange_dialogue import make_payload, validate_speech
from .planning import PLAN_KIND


INTERVALS = {"normal": 90, "slow": 180, "off": 0}
IDLE_SECONDS = 120
PAIR_SECONDS = 300
MAX_CALLS = 12
MAX_PLANS = 4


class StreetDirector:
    """Service-wide limits shared by all tabs, separate from per-world scene state."""
    def __init__(self, client):
        self.client = client
        self.owner = None
        self.task = None
        self.next_time = 0.
        self.next_plan = 0.
        self.planning_session = None
        self.last_start = None
        self.recent = {}
        self.ceiling = min(.01, client.ledger.max_usd * .20)
        self.blocked = False

    @property
    def cost(self):
        return sum(c.usd for c in self.client.ledger.calls if c.kind in ("street", PLAN_KIND))

    @property
    def calls(self):
        return sum(c.kind in ("street", PLAN_KIND) for c in self.client.ledger.calls)

    @property
    def plan_calls(self):
        return sum(c.kind == PLAN_KIND for c in self.client.ledger.calls)

    def eligible(self, session, now):
        return (session.visible > 0 and session.connected > 0 and session.frequency != "off"
                and now - session.last < IDLE_SECONDS and not session.world.chatting)

    def ready(self, session, now):
        interval = INTERVALS[session.frequency]
        return (self.eligible(session, now) and self.owner is None and self.task is None
                and not self.blocked and self.calls + 2 <= MAX_CALLS and now >= self.next_time
                and (self.last_start is None or now - self.last_start >= interval))

    def view(self, session):
        kinds = {"plan", "plan_arrived"}
        if session.world.adaptive:
            kinds.update(("plan_paused", "plan_resumed", "plan_updated", "plan_expired"))
        return {"frequency": session.frequency, "interval": INTERVALS[session.frequency],
                "calls": self.calls, "max_calls": MAX_CALLS,
                "limited": self.blocked or self.calls >= MAX_CALLS or (self.calls == MAX_CALLS - 1 and not self.owner),
                "spent": round(self.cost, 6), "cap": round(self.ceiling, 6),
                "plan_calls": self.plan_calls, "max_plans": MAX_PLANS,
                "plans": [e for e in session.world.events if e["kind"] in kinds][-4:],
                "lines": [e for e in session.world.events if e["kind"] == "street"][-6:]}

    def advance(self, session, now):
        """Called on world ticks only. Claim the whole pair, not just the HTTP request."""
        w = session.world
        if self.owner is session and (not w.encounter or not self.eligible(session, now)):
            if w.encounter:
                w.end_encounter("interrupted")
            self.owner = None
        w.allow_encounters = self.ready(session, now)
        if w.allow_encounters:
            for pair, until in self.recent.items():
                if until > now:
                    w.cooldowns[pair] = max(w.cooldowns.get(pair, 0), w.tick + 1)

    def dispatch(self, session, now):
        w = session.world
        e = w.encounter
        if not e:
            if session is self.owner:
                self.owner = None
            self._consider_plan(session, now)
            return
        if not self.owner:
            self.owner = session
        if (self.owner is not session or self.task or e.state != "participating"
                or e.lines >= 2 or e.next_line > w.tick):
            return
        speaker, listener = e.actors(w.people)
        plan = e.prepare(w.people)
        try:
            payload = make_payload(speaker, listener, e.lines, plan.act, plan.place, e.previous,
                                   w.stamp, plan.notice.text if plan.notice else "")
        except ValueError:
            w.end_encounter("invalid_snapshot")
            self.owner = None
            return
        prompt_tokens = sum(estimate_tokens(m["content"]) for m in payload.render_messages())
        reserve = self.client.ledger.estimate(prompt_tokens, self.client.config.max_tokens)
        remaining_lines = 2 - e.lines
        if (self.calls + remaining_lines > MAX_CALLS or self.cost + reserve * remaining_lines > self.ceiling
                or self.client.ledger.total_usd + reserve * remaining_lines > self.client.ledger.max_usd):
            self.blocked = True
            w.end_encounter("budget")
            self.owner = None
            return
        if not e.lines:
            self.last_start = now
            self.next_time = now + INTERVALS[session.frequency]
            self.recent[tuple(sorted(e.pair))] = now + PAIR_SECONDS
        self.task = asyncio.create_task(self._request(session, e, plan, payload, w.date))

    async def _request(self, session, encounter, plan, payload, day):
        w = session.world
        try:
            error, speech, model = "", "", ""
            try:
                intent, usage = await asyncio.to_thread(self.client.complete, payload, kind="street")
                if usage["degraded"] or usage["latency_ms"] > 5000:
                    error = "unavailable"
                # Some models name the addressee in target for a no-op. Discard
                # the field entirely. The participants and location are local.
                elif (intent.action != "none" or any(intent.scratchpad_patch.values())
                      or not validate_speech(payload, intent.speech)):
                    error = "invalid"
                else:
                    speech, model = intent.speech, usage.get("model", self.client.config.model)
            except BudgetExceeded:
                error = "budget"
                self.blocked = True
            except Exception:
                error = "unavailable"

            async with session.lock:
                if w.encounter is not encounter or self.owner is not session:
                    return
                speaker, listener = encounter.actors(w.people)
                if (not self.eligible(session, time.monotonic()) or w.date != day
                        or encounter.epochs != tuple(w.people[k].epoch for k in encounter.pair)
                        or speaker.busy or listener.busy
                        or math.dist(speaker.body.pos, listener.body.pos) >= ENCOUNTER_RANGE
                        or plan != encounter.prepare(w.people)):
                    w.end_encounter("interrupted")
                    return
                if error:
                    # Never store an unspoken plan or a fallback as either NPC's memory.
                    w.end_encounter(error)
                    if error != "budget":
                        speaker.say(self.client._fallback_intent(payload).speech, w.tick)
                        message = "台词与现场情况不符" if error == "invalid" else "未及时收到有效回复"
                        w.log("street_error", f"街头闲聊暂停，{message}，未写入记忆。", reason=error)
                    return
                encounter.commit(w.people, w.tick, w.stamp, plan, speech)
                w.log("street", f"{speaker.name} · {speech}", speaker=speaker.id, listener=listener.id,
                      pair=encounter.pair, model=model, speech=speech, witness=speaker.memory.items[-1].mem_id,
                      heard=listener.memory.items[-1].mem_id)
        finally:
            self.task = None
            if w.encounter is not encounter and self.owner is session:
                self.owner = None

    def _consider_plan(self, session, now):
        # One background slot shared with street speech. Preserve two calls for
        # a full conversation and never schedule a hidden end-of-chat summary.
        w = session.world
        if self.task or self.owner or w.tick % 10 or not self.eligible(session, now):
            return
        if (self.blocked or now < self.next_plan or self.calls + 3 > MAX_CALLS
                or self.plan_calls >= MAX_PLANS):
            self.local_plan(w)
            return
        for person in w.people.values():
            if person.body.moving:
                continue
            prompt = person.leisure.prepare(w, person)
            if not prompt:
                continue
            budget = self.client.ledger
            upper = sum(len(m["content"].encode("utf8")) + 64 for m in prompt.render_messages())
            reserve = budget.estimate(upper, self.client.config.max_tokens)
            if self.cost + reserve > self.ceiling or budget.total_usd + reserve > budget.max_usd:
                self.local_plan(w)
                return
            self.next_plan = now + INTERVALS[session.frequency]
            person.leisure.next_try = w.tick + 450
            self.planning_session = session
            self.task = asyncio.create_task(self._reflect(session, person, prompt))
            return

    @staticmethod
    def local_plan(world):
        if world.adaptive:
            for person in world.people.values():
                if person.leisure.local_plan(world, person):
                    break

    async def _reflect(self, session, person, prompt):
        try:
            try:
                intent, usage = await asyncio.to_thread(self.client.complete, prompt, kind=PLAN_KIND)
            except BudgetExceeded:
                self.blocked = True
                return
            except Exception:
                return
            async with session.lock:
                if (self.planning_session is not session or not self.eligible(session, time.monotonic())
                        or usage["degraded"] or usage["latency_ms"] > 5000):
                    return
                person.leisure.commit(session.world, person, prompt, intent)
        finally:
            self.planning_session = None
            self.task = None

    def interrupt(self, session):
        if self.planning_session is session:
            self.planning_session = None
        if self.owner is session:
            if session.world.encounter:
                session.world.end_encounter("interrupted")
            self.owner = None
