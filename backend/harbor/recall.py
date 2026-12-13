"""Contextual priority within a resident's already visible, versioned memories."""
from __future__ import annotations

import re

from ..companion import asks_about_walk
from ..lore import stated_player_name
from ..memory_store import ScoredMemory


def declared_name(text: str) -> str:
    if re.search(r"假如|如果|假设|要是", text):
        return ""
    text = re.sub(r"(?:私下里?|今后|从今以后|以后改|以后就|以后请|改)(?=叫我|喊我|称呼我)", "", text)
    text = re.sub(r"我(?:现在|改名|以后)叫(?!什么|啥)", "我叫", text)
    return stated_player_name(text)


def drink_topic(text: str) -> bool:
    return bool(re.search(r"喝|饮料|饮品|冰饮|咖啡|美式|茶|牛奶|豆乳|果汁|可乐|汽水|冰沙|柠檬水|椰乳", text))


def preference_statement(text: str) -> str:
    """Only store the player's own clause, never a model's paraphrase or a hypothetical."""
    if re.search(r"如果|假如|要是|假设|[？?]|吗[。！]?$", text):
        return ""
    clauses = [c.strip() for c in re.split(r"[，,。；;！!\n]", text)]
    for clause in reversed(clauses):
        if (re.search(r"^(?:我|以后|今后|现在|平时|最|改|换成|先戒|不吃|不喝|关于)", clause)
                and re.search(r"喜欢|偏好|最爱|爱喝|爱吃|不喝|不吃|先戒|戒了|改喝|改选|换成|现在选|以后给我|口味", clause)
                and not re.search(r"喜欢你|喜欢您|最爱你|记得|别忘|告诉我", clause)):
            return clause
    return ""


def name_question(text: str) -> str:
    if not re.search(r"我(?:最初|一开始|最早|最开始|以前|原来|现在|改之前|之前|起初|原先)?的?"
                     r"(?:名字|昵称|称呼|叫什么|叫啥)|(?:怎么|如何|怎样)(?:叫我|称呼我)", text):
        return ""
    if not re.search(r"什么|啥|怎么|如何|怎样|记得|吗|哪|[?？]", text):
        return ""
    if re.search(r"最初|一开始|最开始|起初|最早", text):
        return "first"
    return "previous" if re.search(r"以前|改之前|原来|原先|上一个|之前", text) else "current"


def _matches(query: str, text: str, phrases: tuple[str, ...]) -> bool:
    return any(word in query and word in text for word in phrases)


def _topic_match(query: str, text: str) -> bool:
    # Match a title fragment ("读诗会") even if a speaker abbreviated it.
    return any(query[i:i+3] in text for i in range(len(query) - 2))


def prioritize(query: str, rows: list[ScoredMemory], notices, relays, *, lore=None) -> None:
    """Route typed evidence first, then let the numeric ranking fill remaining slots.

    A relay's hidden original is never consulted for text or destination matching.
    For an authoritative update and a newer rumour, the former keeps first place.
    """
    walk = asks_about_walk(query) or re.search(r"(?:我们|咱们|陪我|我俩|一起).{0,9}(?:到过|去过|去哪|走过|走到)", query)
    rest = re.search(r"坐过|坐在哪|坐的哪|一起坐|坐了哪|哪张椅|哪把椅|一起歇", query)
    pending = re.search(r"约好|约定|承诺|答应|说好|待办|没做完|没完成|未完成|还欠|未履行|没办完", query)
    quest = re.search(r"委托|主线|剧情|接下来做|任务|线索|进度", query)
    news = re.search(r"通知|改址|改到|场地|变更|活动地点|最新消息|公告", query)
    receipt = re.search(r"履约|回执|复命|信用|守约|帮过|做过什么", query)
    # A quote is never a receipt. Do not surface even a strong text match
    # outside an explicit question about a past negotiation.
    if not re.search(r"(?:当时|之前|上次|刚才).{0,12}(?:讨论|谈|条件|提议|建议|提过)", query):
        rows[:] = [row for row in rows if "proposal" not in row.item.topic_tags]
    if lore:
        return  # Keep the engine's selected story chapter in the first slot.

    def route(row: ScoredMemory):
        m = row.item
        tags = m.topic_tags
        if m.source_type == "WITNESS":
            if (walk and "shared_walk" in tags) or (rest and "shared_rest" in tags):
                return 0, "shared_receipt"
            if "commitment" in tags and (pending or (quest and m.event_id.startswith("quest:"))
                    or _topic_match(query, m.text) or
                    _matches(query, m.text, ("担保", "同行", "借用", "归还", "检测", "探测仪", "陪测",
                                            "试用", "演示", "集合", "接力", "明信片", "委托"))):
                return 0, "commitment"
            if "fulfilled" in tags and (receipt or quest or _matches(query, m.text, ("明信片", "接力", "演示"))):
                return 0, "fulfilled"
            if "commitment_result" in tags and (receipt or _topic_match(query, m.text)):
                return 1, "commitment_result"
        if (("plot" in tags or "quest" in tags) and
                (quest or _topic_match(query, m.text) or
                 _matches(query, m.text, ("演示", "集合", "接力", "明信片", "署名", "签到")))):
            return 0, "plot"
        if (m.source_type == "DISPATCH" or m.mem_id in relays or "event_board" in tags
                or ("weekend" in tags and m.source_type == "HEARSAY")):
            notice = notices.get(m.mem_id)
            direct = ((notice and notice.title in query) or _topic_match(query, m.text)
                      or _matches(query, m.text, ("演示", "集合", "改址", "出游")))
            if direct or news:
                heard = m.source_type == "HEARSAY"
                return (0 if direct else 2) + int(heard), "relay" if heard else "notice"
        return 4, ""

    def order(row: ScoredMemory):
        tier, reason = route(row)
        if reason:
            row.factors["route"] = reason
            # An explicitly requested receipt/active task must remain actionable.
            if row.cooldown < 1.:
                row.score /= row.cooldown
                row.cooldown = 1.
        if reason == "shared_receipt":
            return tier, -row.item.created_tick, -row.score
        return tier, -row.score, -row.item.created_tick

    rows.sort(key=order)
    # Reserve at most one slot per relevant class before filling by priority.
    # A cluster of near-identical plot records must not crowd out an active
    # obligation or a notice requested in the same sentence.
    protected = {"notice", "commitment", "plot"}
    first = {}
    for row in rows:
        route_name = row.factors.get("route")
        if route_name in protected:
            first.setdefault(route_name, row.item.mem_id)
    if len(first) > 1:
        requested = set(first.values())
        rows.sort(key=lambda r: r.item.mem_id not in requested
                  and r.factors.get("route") != "shared_receipt")
