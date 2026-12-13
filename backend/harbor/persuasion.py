"""Herta can offer to solve the investigation without parting with her instrument.

This module interprets requests and compares feasible options only. Chat, urgency
and persistence never create authority. Inventory owns all proof and execution.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from ..config import TICK_SECONDS


# A single negotiation is scoped to the current player, instrument and investigation.
# Losing patience changes how Herta weighs a lengthy outing, never a safety check.
COOLDOWN = round(45 / TICK_SECONDS)
_TOPIC = re.compile(r"探测仪|探测器|检测仪|仪器|借(?:我|给我|给了我|走|一下|一会|用|过我?|来|出去)"
                    r"(?:了|的|吧|么|吗|一下|一会|一次|一分钟|看看|用用|好不好|好吗|行不行|求|$)|"
                    r"借.{0,3}(?:设备|机器)|归还.{0,3}设备|回执.{0,5}借|帕姆.{0,7}担保|担保.{0,5}(?:借|试用)|"
                    r"代测|陪测|携机|潮位计|潮位记录|码头异响|调查异响|码头.{0,4}(?:取样|采样|测量)|"
                    r"(?:帮我|替我|带你).{0,4}测(?:一|过)|"
                    r"样本.{0,3}(?:测|分析)|(?:测|分析).{0,4}样本|(?:看|用|拿)一下.{0,2}设备|"
                    r"只(?:拿|看|用).{0,3}(?:一会|一分钟|一下)|让我(?:用|看)一(?:下|眼|分钟)|"
                    r"大黑塔.{0,4}借我|借(?:给)?我.{0,2}(?:拜托|求求)|借给过我")
_FOLLOWUP = re.compile(r"求你|拜托|就一次|通融|行行好|给我吧|还给你|已经还|凭什么|一分钟|"
                       r"拿去|试试|试用|担保|好不好|就看看|我保证|我发誓|我有样本|我可以借|给你钱|读数|结果呢")
_HISTORY = re.compile(r"上次|借过|借给过|以前|昨天|之前|曾经|还过|测过|还了没|借了没|已经.{0,4}(?:借|还)|"
                      r"借给了我|借给我了|拿到过|归还过|读数是多少|结果(?:是|呢|如何)|查到什么")


def request_kind(message: str, in_context: bool) -> str:
    text = re.sub(r"[\s，。！？,.!?～~]", "", message)
    if not _TOPIC.search(text) and not (in_context and _FOLLOWUP.search(text)):
        return ""
    if _HISTORY.search(text) and re.search(r"借|过我|还|代测|测过|试用|读数|结果|查到", text):
        return "history"
    if re.search(r"还给|归还|还你|逾期|还回", text):
        return "return"
    if re.search(r"担保|试用|预约", text):
        return "trial"
    if re.search(r"同行|陪我|一起去|带着|陪测|你带|携机", text):
        return "escort"
    if re.search(r"代测|样本|取样|采样|帮我测|替我测|你测|分析", text):
        return "analyze"
    if re.search(r"借|拿去|一分钟|给我|库存|用一下|用一会|拿一下|看一下|看一眼", text):
        return "borrow"
    if re.search(r"码头异响|调查异响|潮位记录|潮位计", text):
        return "investigate"
    return ""


@dataclass
class Negotiation:
    last_tick: int = -COOLDOWN
    request: str = ""
    evidence: tuple = ()
    repeats: int = 0

    def active(self, tick):
        return 0 <= tick - self.last_tick < COOLDOWN

    def interpret(self, message, tick, evidence):
        active = self.active(tick)
        kind = request_kind(message, active)
        if not kind and active and _FOLLOWUP.search(message):
            kind = self.request
        if not kind or kind == "history":
            return kind
        # The player can rephrase or ask for a different route to the same reading.
        # Only a new verified fact (or the cooldown) restores Herta's patience.
        repeated = active and self.evidence == evidence
        self.repeats = min(4, self.repeats + 1) if repeated else 0
        self.request, self.evidence, self.last_tick = kind, evidence, tick
        return kind

    def prefer(self, allowed, energy, duty, previous_return):
        # Local, inspectable tie-breaks specific to Herta. The high value of novel
        # data and cost of leaving her post only matter *after* hard eligibility.
        scores = {"return": 10, "analyze": 6, "trial": 4, "borrow": 3 + 2 * previous_return,
                  "escort": 4 - int(duty >= 50) - int(energy < 45) - self.repeats}
        if self.request in scores:
            scores[self.request] += 4
        best = max(allowed, key=scores.get, default="")
        reason = {
            "return": "优先结清尚未归还的探测仪",
            "analyze": "未分析的两段异常读数有研究价值，代测无需外借",
            "trial": "有效担保预约只覆盖一次有监督的试用",
            "borrow": "上次按约归还" if previous_return else "两件不同的委托均已履约",
            "escort": "可以离岗，两人到码头的路线可通行，仪器仍由我保管",
            "": "",
        }[best]
        return best, reason
