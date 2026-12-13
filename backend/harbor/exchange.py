"""One investigation, four forms of help. Only engine transactions move the device."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .. import world_data
from ..config import INTERACT_RANGE, SHOP_STOCK, START_COINS
from .persuasion import Negotiation
from .solids import surface


ACTIONS = {
    "sample": ("读取潮位计", "pier"),
    "analyze": ("提交样本代测", "herta"),
    "borrow": ("确认借用", "herta"),
    "measure": ("用探测仪测量", "pier"),
    "return": ("归还探测仪", "herta"),
    "escort": ("请她携机同行", "herta"),
    "guarantee": ("申请试用担保", "pompom"),
    "revoke": ("撤回担保", "pompom"),
    "trial": ("当面试用一次", "herta"),
}
HERTA_ACTIONS = tuple(k for k, (_, target) in ACTIONS.items() if target == "herta")


@dataclass(frozen=True)
class TideSample:
    """Read both archived tide traces from the pier gauge. No wall-clock wait."""
    event_id: str
    tick: int
    low_offset: int
    high_offset: int

    @classmethod
    def read(cls, world):
        offset = 4 + world.seed % 6
        return cls(f"tide:{world.seed}:{world.tick}", world.tick, offset, offset + 2)

    @property
    def traces(self):
        return f"低潮偏移 +{self.low_offset}，高潮偏移 +{self.high_offset}"

    @property
    def report(self):
        return f"两次潮位读数同向偏移，平均 +{(self.low_offset + self.high_offset) // 2}。异响来自码头浮标的共振。"


@dataclass
class Inventory:
    coins: int = START_COINS
    stock: int = 1
    borrowed: bool = False
    due_day: int = 0
    coffee: int = 0
    loan_id: str = ""
    last_return_id: str = ""
    late_return: bool = False
    returned_day: int = 0
    overdue: bool = False
    sample: TideSample | None = None
    guarantee_id: str = ""
    escort_id: str = ""
    result: str = ""
    method: str = ""
    result_id: str = ""
    revision: int = 0
    negotiation: Negotiation = field(default_factory=Negotiation)

    def _credit(self, memory):
        if self.last_return_id and not self.late_return:
            if any(m.mem_id == self.last_return_id and "commitment_result" in m.topic_tags
                   for m in memory.visible("player")[0]):
                return [self.last_return_id]
        if self.late_return and self.returned_day == memory.day:
            return []
        return [key for ids in memory.trust().values() for key in ids]

    def evidence_for(self, kind, world):
        """Snapshot the IDs consumed by a confirmation before it closes a loan or permit."""
        if kind == "borrow":
            return self._credit(world.people["herta"].memory)
        if kind == "analyze" and self.sample:
            return [self.sample.event_id]
        if kind in ("measure", "return") and self.loan_id:
            return [self.loan_id]
        if kind in ("trial", "revoke") and self.guarantee_id:
            return [self.guarantee_id]
        return []

    def quote(self, memory):
        if self.borrowed:
            return ("探测仪已逾期，先归还。" if self.overdue else
                    f"探测仪在你手里，请在第 {self.due_day} 天结束前归还。")
        if self.escort_id:
            return "探测仪由我带着。去码头一起测，别掉队。"
        if self.stock <= 0:
            return "仪器已经借出，等归还后再来吧。"
        if self.late_return and self.returned_day == memory.day:
            return "你今天才补还逾期的仪器。今天不再外借，明天再谈。"
        proof = self._credit(memory)
        if not proof:
            return "不外借。明信片和沿岸接力的两张回执都得有。"
        why = "上次按约归还了。" if self.last_return_id in proof else "两张回执我都收到了。"
        return why + "当面确认后可以免费借到明天。"

    @staticmethod
    def _at_pier(world, body):
        return math.dist(body.pos, world.map.points["pier"]) <= INTERACT_RANGE

    def _block(self, kind, world, *, check_route=False):
        """One guard for chat, UI and commit. Only chat and commit plan paths."""
        _, target = ACTIONS[kind]
        if target == "pier":
            if not self._at_pier(world, world.player):
                return "请先到客运码头"
        elif not world.nearby(target):
            return f"请到{world.people[target].name}身边确认"
        if kind == "return":
            return "" if self.borrowed else "没有可以归还的仪器"
        if kind == "revoke":
            return "" if self.guarantee_id else "没有生效中的担保"
        if kind == "borrow":
            memory = world.people["herta"].memory
            if self.borrowed or self.stock <= 0 or self.escort_id or not self._credit(memory):
                return self.quote(memory)
            return ""
        if self.result:
            return "本次调查已经取得读数"
        if kind == "sample":
            return "已有两段潮位记录" if self.sample else ""
        if kind == "measure":
            if not self.borrowed:
                return "请先完成借用"
            return "逾期设备请先归还" if self.overdue else ""
        if kind == "guarantee":
            if self.guarantee_id:
                return "已有试用预约"
            if self.borrowed:
                return "已借用设备，请先归还"
            return ""
        if self.escort_id:
            return "大黑塔正在携机陪测"
        if self.borrowed or self.stock <= 0:
            return self.quote(world.people["herta"].memory)
        if kind == "trial":
            if not self.guarantee_id:
                return "请先找帕姆签发本次调查的试用预约"
            # Only the issuer can attest that this single-use appointment is
            # open. No text from Pom-Pom's private conversations leaves here.
            issued = world.people["pompom"].memory.visible("player")[0]
            if not any(m.event_id == self.guarantee_id and "commitment" in m.topic_tags for m in issued):
                return "担保凭据已失效，请到帕姆处撤回旧预约再申请"
        if kind == "analyze" and (not self.sample or self.sample.tick > world.tick):
            return "到客运码头读取潮位计，再把记录带回来"
        if kind == "escort":
            herta = world.people["herta"]
            if world.companion:
                return "请先结束已有同行"
            if herta.day.needs.energy < 20 or herta.day.needs.hunger > 70:
                return "我得先歇一会儿，晚些再出发"
            if herta.day.needs.duty > 70 or (herta.day.inserted and herta.day.inserted.until > world.tick):
                return "我手里的工作还没完，暂时走不开"
            if check_route:
                goal = world.map.points["pier"]
                floor = surface()
                for body in (herta.body, world.player):
                    if goal not in floor.cells or body.cell not in floor.cells or not floor.route(body.cell, goal):
                        return "去码头的路现在走不通"
        return ""

    def view(self, world):
        actions = []
        for kind, (label, target) in ACTIONS.items():
            if kind == ("return" if not self.borrowed else "borrow"):
                continue
            if kind == ("revoke" if not self.guarantee_id else "guarantee"):
                continue
            if self.result and kind not in ("borrow", "return"):
                continue
            if kind == "sample" and self.sample:
                continue
            if self.escort_id and kind != "revoke":
                continue
            reason = self._block(kind, world)
            actions.append({"kind": kind, "label": label, "target": target, "enabled": not reason,
                            "reason": reason, "token": f"{kind}:{self.revision}"})
        status = []
        if self.borrowed:
            status.append(self.quote(world.people["herta"].memory))
        if self.escort_id:
            status.append("大黑塔携机同行中，两人抵达客运码头后测量。")
        if self.guarantee_id:
            status.append("帕姆已签发一次现场试用预约，可向大黑塔出示。")
        if self.sample and not self.result:
            status.append(f"{self.sample.traces}。可交给大黑塔代测。")
        if not status:
            status.append("异响调查完成。" if self.result else "调查码头异响。取样代测、信用外借、携机同行或担保试用，任选一种。")
        return {"coins": self.coins, "coffee": self.coffee, "stock": self.stock, "borrowed": self.borrowed,
                "due_day": self.due_day, "actions": actions, "summary": "".join(status), "result": self.result}

    def brief(self, world, who):
        if who == "pompom":
            state = "已签发，有效至撤回或调查结束" if self.guarantee_id else "当前无生效预约"
            return "万事屋探测仪担保仅限一次现场试用，须当面申请并由帕姆签发。不能外借。" + state + "。"
        if who != "herta":
            return ""
        state = self.quote(world.people["herta"].memory)
        if self.result_id:
            state += self._history(world.people["herta"].memory)
        return state + "任何新操作都须玩家另行确认。"

    def _history(self, memory):
        lines = []
        visible = {m.mem_id for m in memory.visible("player")[0]}
        if self.result_id in visible:
            lines.append({"analyze": "我替你分析过潮位样本。",
                          "measure": "你归还探测仪时，我读过它存下的测量结果。",
                          "escort": "我们到过码头，当时由我操作仪器。",
                          "trial": "你在我的监督下试用过一次。"}[self.method] + self.result)
        if self.borrowed:
            lines.append("探测仪还在你手里。")
        elif self.last_return_id in visible:
            lines.append("上次确实借过，后来逾期才还。" if self.late_return else "上次确实借过，按约还了。")
        else:
            lines.append("没有把探测仪借给你的记录。")
        return "".join(lines)

    def negotiate(self, world, message):
        """Public, bounded offer. Never execute on a spoken promise or a claimed document."""
        if not world.nearby("herta"):
            return None
        actor = world.people["herta"]
        proof = self._credit(actor.memory)
        kind = self.negotiation.interpret(
            message, world.tick, (self.revision, self.stock, *proof))
        if not kind:
            return None
        # The desk's signed permit and a physical sample have their own event IDs.
        # All other references are to Herta's private, currently visible receipts.
        visible = actor.memory.visible("player")[0]
        open_ids = [m.mem_id for m in visible
                    if m.event_id in (self.loan_id, self.escort_id) and "commitment" in m.topic_tags]
        if kind == "history":
            text = self._history(actor.memory)
            ids = [m.mem_id for m in visible if m.mem_id in (self.last_return_id, self.result_id)]
            return dict(text=text, sources=open_ids + ids, allowed=[], preferred="", requested=kind,
                        reason=text, history=True, nag=0)
        # No amount of credit licenses a different purpose. The confirmation
        # buttons are scoped exclusively to the pier investigation.
        vetoes = world_data.characters()["herta"]["utility_config"]["hard_veto_rules"]
        if any(veto in message for veto in vetoes):
            return dict(text="这种用途我不同意。要查码头的异响，再来和我谈。", sources=[],
                        allowed=[], preferred="", requested=kind, reason="用途触及角色底线",
                        history=False, nag=self.negotiation.repeats)
        reasons = {k: self._block(k, world, check_route=True) for k in HERTA_ACTIONS}
        allowed = [k for k in reasons if not reasons[k]]
        needs = actor.day.needs
        preferred, why = self.negotiation.prefer(allowed, needs.energy, needs.duty, self.last_return_id in proof)
        reason = reasons.get(kind, "")
        if kind == "trial" and "trial" in allowed:
            reason = "帕姆签的是一次现场试用，不能带走。"
        elif kind == "trial" and "borrow" not in allowed and not self.borrowed:
            reason = "担保不允许外借。" + reason
        if self.borrowed or self.escort_id or self.stock <= 0:
            text = self.quote(actor.memory)
        else:
            suggestion = {
                "analyze": "两次偏差居然同向？确认把记录交给我，我来代测。设备归我。",
                "escort": "想查异响？我可以带仪器陪你去码头，确认后再走。",
                "trial": "确认后你可以在我眼前试一次，别带走。",
                "borrow": self.quote(actor.memory),
                "": ("本次调查已有结论。" if self.result else "去码头取两段潮位记录，我再看看。"),
            }[preferred]
            if kind == "borrow" and "回执" in reason and self.negotiation.repeats:
                reason = ("还是那两张回执，换种说法也一样。" if self.negotiation.repeats == 1
                          else "先拿出新证据，别浪费实验时间。")
            text = reason.rstrip("。") + "。" + suggestion if reason else suggestion
        sources = self.evidence_for(preferred, world) or open_ids
        rationale = "。".join(s.rstrip("。") for s in (reason, why) if s)
        return dict(text=text, sources=sources, allowed=allowed, preferred=preferred, requested=kind,
                    reason=rationale or text, history=False, nag=self.negotiation.repeats)

    def rollover(self, world):
        if self.borrowed and world.date > self.due_day and not self.overdue:
            self.overdue = True
            self.revision += 1
            text = "探测仪借用已逾期，请尽快归还。"
            world.people["herta"].memory.add(text, "WITNESS", world.tick, world.stamp,
                private_with_player=True, event_id=self.loan_id + ":overdue",
                event_day=world.date, topic_tags=["instrument", "overdue", "depends:" + self.loan_id])
            world.log("exchange", text)

    def _close_guarantee(self, world, reason):
        if self.guarantee_id:
            world.people["pompom"].memory.resolve_commitment(self.guarantee_id, reason,
                                                              world.tick, world.stamp)
            self.guarantee_id = ""

    def _finish(self, world, method):
        """One report per harbor. No side route ever adds a device to the backpack."""
        sample = self.sample if method == "analyze" else TideSample.read(world)
        self.method, self.result = method, sample.report
        self._close_guarantee(world, "探测仪现场试用预约已核销。" if method == "trial"
                              else "调查已结案，未使用的试用预约自动失效。")
        if method == "measure":
            return "你在码头用借来的仪器完成了测量。" + self.result + "请记得归还。"
        if method == "escort":
            return "我们在码头完成了测量，由我操作探测仪。" + self.result
        text = ("我已用探测仪代测两段潮位样本。" if method == "analyze"
                else "帕姆的预约已核销。你在我监督下用探测仪回放了码头记录。") + self.result
        item = world.people["herta"].memory.add(text + "仪器未外借。", "WITNESS", world.tick, world.stamp,
            private_with_player=True, topic_tags=["instrument", method], event_day=world.date,
            event_id=f"tide:{method}:{self.revision}", event_location=world.map.near(world.player.pos))
        self.result_id = item.mem_id
        return text

    def end_escort(self, world, arrived=False):
        if not self.escort_id:
            return
        trip = world.companion
        actor = world.people["herta"]
        together = (arrived and trip and trip.agent_id == "herta" and trip.destination == "pier"
                    and self._at_pier(world, world.player) and self._at_pier(world, actor.body))
        text = self._finish(world, "escort") if together else "陪测中止，仪器仍由我保管。没有取得读数。"
        item = actor.memory.resolve_commitment(self.escort_id, text, world.tick, world.stamp,
                                               place="pier" if together else "")
        if together and item:
            self.result_id = item.mem_id
        self.escort_id = ""
        self.stock += 1
        self.revision += 1
        actor.say(text, world.tick)
        world.log("exchange", text)

    def apply(self, command, world, token=""):
        if command == "buy":
            if not world.nearby("bangboo"):
                raise ValueError("请先到奇物摊")
            price = SHOP_STOCK["iced_americano"]["price"]
            if self.coins < price:
                raise ValueError("余额不足")
            self.coins -= price
            self.coffee += 1
            return f"已购买冰美式，扣除 {price} 币。"
        if command not in ACTIONS:
            raise ValueError("未知仪器操作")
        if token and token != f"{command}:{self.revision}":
            raise ValueError("探测仪状态有变化，请根据最新条件重新确认")
        if reason := self._block(command, world, check_route=True):
            if command == "borrow" and world.nearby("herta"):
                return reason
            raise ValueError(reason)
        if command in HERTA_ACTIONS and command != "escort":
            world.interrupt("herta")
        key = f"instrument:{command}:{self.revision}"
        memory = world.people["herta"].memory
        place = world.map.near(world.player.pos)
        if command == "sample":
            self.sample = TideSample.read(world)
            text = "已从码头潮位计读取两段记录，" + self.sample.traces + "。把记录带给大黑塔。"
        elif command == "guarantee":
            pom = world.people["pompom"]
            world.interrupt("pompom")
            text = "我签好担保了帕。只限这次调查，找大黑塔当面试用一次。撤回或结案后失效。"
            pom.memory.commitment(key, text, world.tick, world.stamp, place=place)
            pom.say(text, world.tick)
            self.guarantee_id = key
        elif command == "revoke":
            text = "帕姆已撤回本次探测仪试用担保。"
            self._close_guarantee(world, text)
        elif command == "borrow":
            self.loan_id = key
            self.stock -= 1
            self.borrowed = True
            self.due_day = world.date + 1
            text = f"探测仪已放入背包，请在第 {self.due_day} 天结束前归还。"
            memory.commitment(key, f"我已借出探测仪，联络官须在第 {self.due_day} 天结束前归还。",
                              world.tick, world.stamp, place=place)
        elif command == "return":
            self.late_return = self.overdue or world.date > self.due_day
            self.returned_day = world.date
            text = "大黑塔收回了探测仪。" + ("本次逾期归还。" if self.late_return else "本次按约归还。")
            item = memory.resolve_commitment(self.loan_id, text, world.tick, world.stamp, place=place)
            self.last_return_id = item.mem_id if item else ""
            if self.method == "measure" and not self.result_id:
                # The researcher only learns about unsupervised measurements
                # when the player physically returns the instrument.
                data = memory.add("收回探测仪时我读了本次调查记录。" + self.result, "WITNESS",
                                  world.tick, world.stamp, event_id=self.loan_id + ":report",
                                  event_day=world.date, event_location=place, private_with_player=True,
                                  topic_tags=["instrument", "report"])
                self.result_id = data.mem_id
            self.borrowed = self.overdue = False
            self.loan_id = ""
            self.due_day = 0
            self.stock += 1
        elif command == "escort":
            world.interrupt("herta")
            world.follow("herta", "pier", equipment=True)
            world.navigate("pier")
            self.escort_id = key
            self.stock -= 1
            text = "我带探测仪，咱们一起去码头。到场再测量。"
            memory.commitment(key, text, world.tick, world.stamp, place="pier")
        else:
            text = self._finish(world, command)
        self.revision += 1
        return text
