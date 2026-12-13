"""Invited → walkingOver → participating, ported from AI Town @ 9a1bd4c.
Copyright (c) 2023 a16z-infra. MIT, see frontend-3d/public/credits/harbor/.
Python owns timing, four-neighbour A*, proximity, interruption and provenance.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from ..config import ENCOUNTER_RANGE
from .knowledge import Notice
from .map import Cell, POSTS, harbor

# Authored public invitations. They reference only the speaker's own free-time plan.
INVITES = {
    "pompom": "列车长也得歇歇脚帕。一起去{place}转转？",
    "hutao": "我有了上半句，去{place}走一圈，帮我想个下半句？",
    "herta": "刚好有个观察角度要试。去{place}，你来当第二双眼睛？",
    "zhongli": "此刻风向正好。可愿同往{place}，看看海上的帆？",
    "aventurine": "今天运气不错。到{place}坐坐，聊聊下一站？",
    "nicole": "账本合上了。一起去{place}看看？说好啊，咱们各付各的。",
}
ANSWERS = {
    "pompom": "好呀！到{place}可别掉队帕。",
    "hutao": "就去{place}！说不定路上还能捡到一句好诗。",
    "herta": "行，{place}见。正好换个环境想问题。",
    "zhongli": "那便同去{place}吧。沿途也值得一看。",
    "aventurine": "去{place}？这笔时间我愿意押。",
    "nicole": "成交，去{place}。车费能省就省，咱们走过去。",
}


@dataclass(frozen=True)
class Utterance:
    act: str
    place: str
    text: str
    notice: Notice | None = None


@dataclass
class Encounter:
    pair: tuple[str, str]
    epochs: tuple[int, int]
    started: int
    state: str = "invited"
    rendezvous: tuple[Cell, Cell] | None = None
    next_line: int = 0
    lines: int = 0
    topic: str = ""
    proposed: str = ""
    agreed: bool = False
    previous: str = ""
    origin: Notice | None = None

    @classmethod
    def invite(cls, a, b, tick):
        if a.id == b.id or a.busy or b.busy or "bangboo" in (a.id, b.id):
            return None
        return cls((a.id, b.id), (a.epoch, b.epoch), tick)

    def step(self, people, tick: int, dt: float, game_time: str, *, defer=False):
        a, b = (people[k] for k in self.pair)
        if a.busy or b.busy or (a.epoch, b.epoch) != self.epochs:
            return "interrupted"
        if tick - self.started > 550:
            return "timeout"
        if self.state == "invited":
            if min(a.day.needs.energy, b.day.needs.energy) < 20:
                return "declined"
            path = harbor().route(a.body.cell, b.body.cell)
            if not path:
                return "unreachable"
            i = len(path) // 2
            self.rendezvous = path[i], path[max(0, i-1)]
            self.state = "walkingOver"
        if self.state == "walkingOver":
            if math.dist(a.body.pos, b.body.pos) >= ENCOUNTER_RANGE:
                for person, cell, other in zip((a, b), self.rendezvous, (b, a)):
                    person.activity = "去见" + other.name
                    person.body.plan(cell)
                    person.body.advance(2.6 * dt)
                return ""
            self.state = "participating"
            self.next_line = tick
            for p, other in ((a, b), (b, a)):
                p.body.stop()
                p.body.face(other.body.pos)
                p.activity = "和" + other.name + "聊天"
        if math.dist(a.body.pos, b.body.pos) >= ENCOUNTER_RANGE:
            return "separated"
        if tick >= self.next_line:
            if self.lines >= 2:
                return "finished"
            if not defer:
                self.commit(people, tick, game_time, self.prepare(people))
        return ""

    def actors(self, people):
        return people[self.pair[self.lines]], people[self.pair[1-self.lines]]

    def prepare(self, people):
        return self.plan(*self.actors(people), self.topic, self.proposed)

    def commit(self, people, tick, game_time, plan, text=None):
        speaker, listener = self.actors(people)
        line = text or plan.text
        if not self.lines:
            self.topic, self.proposed, self.origin = plan.act, plan.place, plan.notice
        else:
            self.agreed = plan.act == "accept"
        self.record(speaker, listener, tick, game_time, plan, line, self.origin,
                    f"street:{self.started}:{self.pair[0]}:{self.pair[1]}")
        self.previous = line
        self.next_line = tick + 18
        self.lines += 1

    @staticmethod
    def speak(speaker, listener, tick, game_time, reply_to="", proposed=""):
        plan = Encounter.plan(speaker, listener, reply_to, proposed)
        Encounter.record(speaker, listener, tick, game_time, plan, plan.text, plan.notice,
                         f"street:{tick}:{speaker.id}:{listener.id}")
        return plan.act, plan.place

    @staticmethod
    def plan(speaker, listener, reply_to="", proposed=""):
        # The sender may pass on only public dispatches, never a whole memory object.
        visible, _ = speaker.memory.visible(listener.id)
        told = {tag for item in visible if item.source_type == "WITNESS" for tag in item.topic_tags}
        prefix = f"told:{listener.id}:"
        source = next((m for m in reversed(visible) if m.source_type == "DISPATCH"
                       and m.mem_id in speaker.memory.notices and not m.private_with_player
                       and prefix + m.mem_id not in told), None) if not reply_to else None
        place = proposed
        if reply_to == "notice":
            act = "acknowledge"
            text = f"谢谢你，{listener.name}。我先记下来，出发前再找主办人核对。"
        elif reply_to == "invite":
            n = speaker.day.needs
            if n.energy < 20 or n.duty > 70 or n.hunger > 70:
                act, text = "decline", "我还有点事没办好，这回先不去了。"
            else:
                act = "accept"
                text = ANSWERS[speaker.id].format(place=harbor().name(proposed))
        elif source:
            act = "notice"
            text = f"{listener.name}，我收到一条消息。{source.text}"
            place = source.event_location
        else:
            act, place = "invite", POSTS[speaker.id][2]
            text = f"{listener.name}，" + INVITES[speaker.id].format(place=harbor().name(place))
        return Utterance(act, place, text, speaker.memory.notices[source.mem_id] if source else None)

    @staticmethod
    def record(speaker, listener, tick, game_time, plan, text, origin, exchange_id):
        # Only published speech is written. Hearing a statement is never a first-hand fact.
        speaker.say(text, tick)
        heard = f"{speaker.name}对我说，{text}"
        event_id = f"meeting-{speaker.id}-{tick}"
        tags = ["from:" + speaker.id, "origin:" + event_id, plan.act, exchange_id]
        own = ["speech", "to:" + listener.id, plan.act, exchange_id]
        if origin:
            # Tie both speakers' recollections to the version each can actually access.
            relay_id = f"relay:{origin.id}:{listener.id if plan.notice else speaker.id}"
            own.append("depends:" + (origin.id if plan.notice else relay_id))
            tags.append("depends:" + origin.id)
        if plan.notice:
            own.append(f"told:{listener.id}:{plan.notice.id}")
            listener.memory.hear(plan.notice, heard, tick, game_time, exchange_id=exchange_id)
            speaker.memory.mark_used([plan.notice.id], tick, listener=listener.id)
        elif not any(tags[1] in item.topic_tags for item in listener.memory.items):
            listener.memory.add(heard, "HEARSAY", tick, game_time, seen_by=[listener.id],
                                topic_tags=tags, event_id=event_id, event_day=speaker.memory.day)
        speaker.memory.add(f"我对{listener.name}说过，{text}", "WITNESS", tick, game_time,
                           topic_tags=own, event_id=f"said:{tick}", event_day=speaker.memory.day)
