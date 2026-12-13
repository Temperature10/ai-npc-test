"""Bind ai-npc-world's compiled templates to a seeded harbor. No player-supplied stage IDs."""
from __future__ import annotations

import json
import math
import random
import re
from dataclasses import dataclass, field

from ..config import DATA_DIR, INTERACT_RANGE
from ..world_data import display_name
from .map import POSTS, harbor

TEMPLATES = json.loads((DATA_DIR / "harbor_quests.json").read_text(encoding="utf8"))
TITLES = {"explore": "潮汐演示会", "investigate": "署名的明信片", "chain": "沿岸接力"}
BRIEFS = {
    "explore": "工坊的演示可能改址。问帕姆，带回现场签到章。",
    "investigate": "帮大黑塔找到寄信人。检查落款，再当面核对。",
    "chain": "让三位旅客依次签收，带回完整的航线记录。",
}

# Restrict the guard to assignments, so questions about the town clock, a
# resident's personal routine or the player's own plans can still mention time.
QUEST_TOPICS = (*TITLES.values(), "委托", "奇物演示", "演示会", "海边集合", "明信片", "签到", "复命")
QUEST_TIME = re.compile(
    r"\d{1,2}[:：]\d{2}|(?:凌晨|早上|上午|中午|下午|傍晚|晚上)?(?:\d{1,2}|[两二三四五六七八九十零]{1,3})[点时]"
    r"|(?:上午|下午|凌晨|中午)一点|(?:今天|明天|今晚|明晚|当天|日落|天黑|午夜|中午)(?:之)?前"
    r"|(?:今天|明天|今晚|明晚|当天|本日)(?:之)?内|(?:必须|最晚|只能|请在|务必)(?:在)?(?:今天|明天|今晚|明晚|当天)"
    r"|(?:\d+|[一二两三四五六七八九十]+)(?:分钟|小时|天)内|截止到?|逾期|过时不候|来晚了|已经结束"
)


@dataclass
class Quest:
    kind: str
    seed: int
    stages: list[dict] = field(init=False)
    index: int = 0
    hint_place: str = ""
    handoff: str = ""
    receipts: list[dict] = field(default_factory=list)

    def __post_init__(self):
        rng = random.Random(self.seed)
        team = ["zhongli", "hutao", "aventurine", "nicole"]
        rng.shuffle(team)
        slots = {"issuer": "pompom" if self.kind == "explore" else "herta",
                 "contact": team[0], "clue": POSTS[team[0]][0],
                 "first": team[0], "second": team[1], "third": team[2],
                 "destination": rng.choice(["cafe", "pier"])}
        self.stages = []
        for stage in TEMPLATES[self.kind]:
            if "talk" in stage:
                self.stages.append({"npc": slots[stage["talk"]]})
            else:
                self.stages.append({"place": slots[stage["visit"]], "radius": stage["radius"]})

    @property
    def done(self):
        return self.index >= len(self.stages)

    @property
    def current(self):
        return {} if self.done else self.stages[self.index]

    @property
    def host(self):
        return self.stages[0]["npc"]

    def can_interact(self, world):
        if self.done:
            return False
        if "npc" in self.current:
            return world.nearby(self.current["npc"])
        if self.kind == "explore" and not self.confirmed(world):
            return False
        target = harbor().points[self.current["place"]]
        return math.dist(world.player.pos, target) <= self.current["radius"]

    def confirmed(self, world):
        received = world.people[self.host].memory.notices.get(self.handoff)
        return (world.delivered and received == world.notice
                and self.hint_place == world.notice.destination)

    def view(self, world):
        npc = self.current.get("npc", "")
        # Never expose the destination from the checker as a navigation aid.
        place = "" if npc or self.done else self.hint_place
        action = "回去复命" if self.index == len(self.stages)-1 else "交谈"
        hint = (f"与{display_name(npc)}{action}" if npc else
                "已复命，委托完成" if self.done else
                f"去{harbor().name(place)}核对现场" if place else "回去向帕姆确认地点")
        if self.kind == "explore" and self.index == 1 and not self.confirmed(world):
            if world.delivered:
                npc, place, hint = self.host, "", "帕姆已签收新通知。回去听听更正。"
            elif place and harbor().near(world.player.pos, self.current["radius"]) == place:
                place, hint = "", "这里没有演示。让帕姆签收工坊来信，再找他核对。"
            else:
                hint = "手册上的地址还没确认。先让帕姆签收来信。"
        return {"id": self.kind, "seed": self.seed, "title": TITLES[self.kind], "brief": BRIEFS[self.kind],
                "stage": self.index, "total": len(self.stages), "done": self.done, "npc": npc,
                "place": place, "ready": self.can_interact(world), "hint": hint}

    def interact(self, world):
        if self.done:
            raise ValueError("这项委托已完成")
        if not self.can_interact(world):
            raise ValueError("请先走到委托人身边或到达指定地点")
        npc = self.current.get("npc")
        last_step = self.index == len(self.stages)-1
        title = TITLES[self.kind]
        if npc:
            actor = world.people[npc]
            world.interrupt(npc)
            actor.body.face(world.player.pos)
            if last_step:
                text = f"「{title}」的回执收到了。多谢你亲自跑这一趟。"
                actor.memory.receipt(f"{self.kind}-{self.seed}", text, world.tick, place=POSTS[npc][0])
                if actor.memory.trust() and npc == "herta":
                    text += world.inventory.quote(actor.memory)
            elif self.kind == "explore":
                # This assignment needs the actual NPC's response, including a validated point_at.
                reply = world.talk(npc, "奇物演示在哪里举办？")
                if not reply["target"] or reply["action"] != "point_at":
                    return reply["speech"]
                self.hint_place = reply["target"]
                if world.delivered:
                    # A model pointing elsewhere cannot attest to a notice it did not follow.
                    if self.hint_place != world.notice.destination:
                        self.hint_place = ""
                        return "指路和工坊的通知对不上，请重新向帕姆确认。"
                    self.handoff = world.notice.id
                text = reply["speech"]
            elif self.kind == "investigate":
                if self.index == 0:
                    self.hint_place = self.stages[1]["place"]
                    text = f"明信片上只有一枚{harbor().name(self.hint_place)}的邮戳。帮我找找落款吧。"
                else:
                    text = "是我寄的！把这枚海星印章带回去，她就知道了。"
            else:
                nxt = self.stages[self.index + 1]["npc"]
                text = ("请把这份记录交给" if self.index == 0 else "签好了。接下来去找") + display_name(nxt) + "。"
            if actor.memory.adaptive:
                key = f"quest:{self.kind}:{self.seed}"
                # Only record encounters this resident actually attended. The signer
                # never learns whether a later stage elsewhere succeeded.
                if last_step:
                    actor.memory.resolve_commitment(key, f"联络官完成了「{title}」，已当面复命。",
                                                    world.tick, world.stamp)
                elif self.index == 0:
                    actor.memory.commitment(key, f"我委托联络官办理「{title}」，等对方回来复命。",
                                            world.tick, world.stamp)
                if self.kind != "explore" and not last_step:
                    # The dispatch is already versioned. Never duplicate its old
                    # destination in an unversioned story memory.
                    actor.memory.add(f"办理「{title}」时我对联络官说过，{text}", "WITNESS",
                                     world.tick, world.stamp, private_with_player=True,
                                     topic_tags=["plot", "quest"], event_day=world.date,
                                     event_id=f"{key}:stage:{self.index}")
            actor.say(text, world.tick)
        else:
            here = self.current["place"]
            text = (f"签到成功，已经领到{harbor().name(here)}的入场章。"
                    if self.kind == "explore" else "邮戳下的签名是" + display_name(self.stages[2]["npc"]) + "。")
        self.receipts.append({"stage": self.index, "tick": world.tick, "pos": world.player.pos,
                              "who": npc, "at": self.current.get("place"), "notice": self.handoff})
        self.index += 1
        if self.done:
            world.completed.add(self.kind)
        return text
