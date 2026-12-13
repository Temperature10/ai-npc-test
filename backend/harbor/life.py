"""Needs, daily schedule, and interruptible plans for one resident.

Needs and target priority ported from ugonfor/ai-npc-world @ ca01733
packages/core/src/main.js L1371–1391, L2298–2325 and core/constants.js.
Copyright (c) 2026 Hyogon Ryu (ugonfor). MIT, see frontend-3d/public/credits/harbor/.
Adapted locations and simulated time. Plan insertion is a deterministic alternative
to the LLM rewrite step in Generative Agents plan.py, not a generative planner.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .map import POSTS
from .upstream.ga_schedule import compress_day, get_f_daily_schedule_index


@dataclass
class Needs:
    hunger: float = 30
    energy: float = 90
    social: float = 65
    fun: float = 55
    duty: float = 20

    def update(self, dt: float, at: str, work: str, hobby: str, together: bool):
        self.hunger += dt * .08
        self.energy -= dt * .05
        self.social -= dt * .03
        self.fun -= dt * .04
        self.duty += dt * .06
        if at in ("cafe", "shop") and self.hunger > 30:
            self.hunger -= dt * 2.
        if at == "agency":
            self.energy += dt * .5
        if together:
            self.social += dt * .3
        if at in ("bench", hobby, "fountain"):
            self.fun += dt * .4
        if at == work:
            self.duty -= dt * .8
        for key, val in vars(self).items():
            setattr(self, key, min(100, max(0, val)))


@dataclass(frozen=True)
class Plan:
    place: str
    activity: str
    reason: str
    until: int = 0


@dataclass
class Day:
    who: str
    needs: Needs = field(default_factory=Needs)
    inserted: Plan | None = None
    schedule: list = field(init=False)

    def __post_init__(self):
        work, activity, hobby = POSTS[self.who]
        rest = Plan("agency", "准备休息", "日程")
        shift = Plan(work, activity, "日程")
        stroll = Plan(hobby, "晚间散步", "日程")
        self.schedule = compress_day([rest] * 7 + [shift] * 10 + [stroll] * 4 + [rest] * 3)

    def insert(self, plan: Plan):
        # Temporarily override one segment, keeping the rest of the day intact.
        self.inserted = plan

    def outing(self, choices, visited):
        """Local first stop when background generation has no slot. No invented visits."""
        work, _, hobby = POSTS[self.who]
        n = self.needs
        priority = ("cafe" if n.hunger > 45 else "", "fountain" if n.social < 40 else "",
                    hobby, work, *choices)
        fresh = set(choices) - visited
        return next(place for place in priority if place in (fresh or choices))

    def target(self, minute: int, tick: int):
        work, activity, hobby = POSTS[self.who]
        n = self.needs
        if self.inserted and self.inserted.until <= tick:
            self.inserted = None
        if n.energy < 20:
            return Plan("agency", "回联络站歇脚", "体力低")
        if n.hunger > 70:
            return Plan("cafe" if ord(self.who[0]) % 2 == 0 else "shop", "找点吃的", "饿了")
        if self.inserted:
            return self.inserted
        if n.duty > 70:
            return Plan(work, activity, "积压工作")
        if n.fun < 20:
            return Plan(hobby, "放松一下", "想散步")
        if n.social < 30:
            return Plan("fountain", "找人聊天", "想见朋友")
        return self.schedule[get_f_daily_schedule_index(self.schedule, minute)][0]
