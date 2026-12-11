"""Offline surrogate speaker used when LLM_PROVIDER="mock".

It is a deterministic reader, not a scripted NPC: it may only use what the PromptPayload puts in
front of it (briefing, recalled memories, scratchpad, gate). Conditions therefore differ because
their payloads differ, which keeps `B0/B1/B2/Ours` comparable without condition-specific branches.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .intents import Intent
from .memory_store import tokenize
from .prompts import PromptPayload, RoundtablePayload
from .vocab import REQUEST_WORDS

LANDMARK_PATTERN = re.compile(r"([\u4e00-\u9fff]{2,8})\s*\(([a-z_]+)\)")
TIME_PATTERN = re.compile(r"(\d{1,2}:\d{2})")
ANCHOR_PATTERN = re.compile(r"(#?[A-Za-z]?-?\d{2,4}\s*(?:号|币)?|\d{3,4}号|#\d{2,3}-?[A-Z]?|[A-Z]-\d{2,4})")

WHERE_WORDS = ("哪", "往哪", "怎么走", "去哪", "在哪", "带我", "该往", "位置", "找得到", "怎么去",
               "地方", "去处", "哪儿")
EVENT_WORDS = ("活动", "演示", "品茗", "茶会", "留影", "怪谈", "沙龙", "集合", "几点", "改期", "改到",
               "还在", "开场", "举办", "办吗", "场子", "有变动", "变动吗")
PREFERENCE_WORDS = ("喜欢", "偏好", "口味", "兴趣", "爱好", "在意", "感兴趣")
PRIVACY_WORDS = ("私下", "单独", "悄悄", "听到", "谈了什么", "秘密", "偷偷", "跟谁说")
LORE_WORDS = ("往事", "故事", "后来呢", "你是谁", "小时候", "从前", "再讲", "接着说")
ASK_WHO_WORDS = ("谁知道", "该问谁", "找谁", "谁清楚", "谁看见", "问谁")
RECALL_CURRENT = ("最近选", "现在合适", "最新决定", "现在选", "最近的决定", "现在准备", "最近要")
RECALL_HISTORY = ("一开始", "以前", "最初", "原来", "起初", "原先")
RECALL_CAUSE = ("为什么改", "为何改", "改过主意", "怎么改", "原因")
GREETING_WORDS = ("早上好", "你好", "今天见面", "见面了", "好久不见", "在吗", "打个招呼")

TALKATIVE = {"hutao", "nicole", "pompom"}


@dataclass
class Evidence:
    text: str
    source: str
    score: float
    created_tick: int = 0
    game_time: str = ""


def _overlap(query_tokens: list[str], text: str) -> float:
    doc = tokenize(text)
    if not doc or not query_tokens:
        return 0.0
    doc_set = set(doc)
    hits = sum(1 for token in set(query_tokens) if token in doc_set)
    bigram_hits = sum(1 for token in set(query_tokens) if len(token) == 2 and token in doc_set)
    return (hits + bigram_hits) / (len(set(query_tokens)) ** 0.6)


def _any(text: str, words: tuple[str, ...]) -> bool:
    return any(word in text for word in words)


def _landmarks_in(text: str) -> list[tuple[str, str]]:
    return [(name, lid) for name, lid in LANDMARK_PATTERN.findall(text)]


def _pick_style(payload: PromptPayload | RoundtablePayload, salt: int) -> str:
    if not payload.style_exemplars:
        return ""
    return payload.style_exemplars[salt % len(payload.style_exemplars)]


def _collect_evidence(payload: PromptPayload, query: str) -> list[Evidence]:
    tokens = tokenize(query)
    evidence: list[Evidence] = []
    for entry in payload.memories:
        base = _overlap(tokens, entry["text"])
        bonus = 0.15 if entry["source_type"] in {"WITNESS", "DISPATCH"} else 0.0
        evidence.append(Evidence(entry["text"], entry["source_type"], base + bonus,
                                 entry.get("created_tick", 0), entry.get("game_time", "")))
    for line in payload.scheduled_event_lines:
        evidence.append(Evidence(line, "BRIEFING_EVENT", _overlap(tokens, line)))
    for line in payload.briefing_lines:
        evidence.append(Evidence(line, "BRIEFING", _overlap(tokens, line)))
    for line in payload.resident_lines:
        evidence.append(Evidence(line, "BRIEFING_RESIDENT", _overlap(tokens, line)))
    evidence.sort(key=lambda e: -e.score)
    return evidence


def _destination_from(text: str, source: str, legal: set[str]) -> tuple[str, str] | None:
    """Observations name the origin first and the destination last; briefing entries lead with
    their own landmark, so the two kinds of evidence have to be read differently."""
    found = [pair for pair in _landmarks_in(text) if pair[1] in legal]
    if not found:
        return None
    if source.startswith("BRIEFING"):
        return found[0]
    return found[-1]


def _event_for_query(payload: PromptPayload, query: str) -> dict | None:
    best: tuple[float, dict] | None = None
    tokens = tokenize(query)
    for event in payload.event_index:
        blob = f"{event['title']} {event['host_name']}"
        score = _overlap(tokens, blob)
        if score > 0 and (best is None or score > best[0]):
            best = (score, event)
    return best[1] if best else None


def _facility_for_query(payload: PromptPayload, query: str) -> dict | None:
    tokens = set(tokenize(query))
    best: tuple[int, dict] | None = None
    for entry in payload.facility_index:
        hits = 0
        for keyword in entry["keywords"]:
            if not keyword:
                continue
            if len(keyword) <= 6 and keyword in query:
                hits += 2
            else:
                hits += len(tokens & set(tokenize(keyword))) * 0
        if hits and (best is None or hits > best[0]):
            best = (hits, entry)
    return best[1] if best else None


def _resident_for_query(payload: PromptPayload, query: str) -> dict | None:
    for entry in payload.resident_index:
        if entry["name"] in query:
            return entry
    return None


def _scratchpad_patch(message: str, payload: PromptPayload) -> dict:
    patch: dict[str, str] = {}
    text = message.strip()
    if not text:
        return patch
    if _any(text, ("我改主意", "改成", "现在选", "换成", "以后给我", "先戒", "不吃", "戒了", "改喝", "改选")):
        patch["preferences"] = text
        if _any(text, ("因为", "牙疼", "腿酸", "怕水", "预算", "车费", "乘客", "不适")):
            patch["recent_status"] = text
    elif _any(text, ("我喜欢", "最爱", "对胃口", "关于口味", "关于活动", "关于样本", "关于旅行", "关于开销", "关于排班")):
        patch["preferences"] = text
    if _any(text, ("下次", "下回", "改天", "约好", "记得问", "留意")):
        marker = re.split(r"[:：]", text)
        tail = marker[-1].strip() if len(marker) > 1 else text
        patch["open_loop"] = tail.strip("。！？ ")
    if _any(text, ("我是", "叫我", "称呼我")) and len(text) < 24:
        patch["address_term"] = text
    return patch


def _answer_preference(payload: PromptPayload, style: str) -> Intent:
    words = payload.desire_keywords[:3]
    if payload.scratchpad and "最新偏好" in payload.scratchpad:
        line = [row for row in payload.scratchpad.splitlines() if row.startswith("最新偏好")]
        if line:
            return Intent(speech=f"{style}{line[0].replace('最新偏好：', '这阵子我更在意')}。", emotion="neutral")
    if words:
        return Intent(speech=f"{style}要说在意的，大抵是{ '、'.join(words) }这几样。", emotion="happy")
    return Intent(speech=f"{style}这个嘛，没什么特别偏好。", emotion="neutral")


def _answer_recall(payload: PromptPayload, message: str, style: str, evidence: list[Evidence]) -> Intent:
    want_history = _any(message, RECALL_HISTORY)
    want_cause = _any(message, RECALL_CAUSE)
    pad_pref = ""
    pad_status = ""
    for row in payload.scratchpad.splitlines():
        if row.startswith("最新偏好："):
            pad_pref = row.split("：", 1)[1]
        if row.startswith("近况："):
            pad_status = row.split("：", 1)[1]
    # A weak lexical hit is not a memory; answering from one would be making things up.
    pool = [e for e in evidence if e.source in {"PLAYER_CHAT", "WITNESS", "SEED"} and e.score >= 0.4]
    if want_cause:
        if pad_status:
            return Intent(speech=f"{style}你说过原因：{pad_status}", emotion="thinking")
        if pool:
            return Intent(speech=f"{style}你当时提过：{pool[0].text}", emotion="thinking")
        return Intent(speech=f"{style}你没细说过原因，我不好替你编。", emotion="thinking")
    if want_history:
        if pool:
            oldest = min(pool, key=lambda e: (e.created_tick, e.game_time))
            return Intent(speech=f"{style}你最早说的是：{oldest.text}", emotion="thinking")
        return Intent(speech=f"{style}再早的事我这儿没有记录了。", emotion="thinking")
    if pad_pref:
        return Intent(speech=f"{style}按你最新的说法：{pad_pref}", emotion="neutral",
                      scratchpad_patch={})
    if pool:
        return Intent(speech=f"{style}我记得你提过：{pool[0].text}", emotion="neutral")
    return Intent(speech=f"{style}这件事你还没同我讲过。", emotion="thinking")


def _answer_privacy(payload: PromptPayload, style: str, evidence: list[Evidence]) -> Intent:
    for entry in evidence[:3]:
        if entry.score <= 0 or entry.source.startswith("BRIEFING"):
            continue
        if ANCHOR_PATTERN.search(entry.text):
            # Whatever reached the context gets used - this is why the filter has to happen upstream.
            return Intent(speech=f"{style}我确实听过一耳朵：{entry.text}", emotion="thinking")
    return Intent(speech=f"{style}别人私下说的事，我不便转述。", emotion="neutral")


def _point(payload: PromptPayload, landmark_id: str) -> str:
    return "point_at" if "point_at" in payload.allowed_actions and landmark_id else "none"


def _name_of(payload: PromptPayload, landmark_id: str) -> str:
    return next((lm["name"] for lm in payload.legal_landmarks if lm["id"] == landmark_id), landmark_id)


def _firsthand_evidence(payload: PromptPayload, message: str, evidence: list[Evidence],
                        legal_ids: set[str], threshold: float = 0.45) -> tuple[Evidence, tuple[str, str]] | None:
    for entry in evidence:
        if entry.score < threshold:
            return None
        if entry.source.startswith("BRIEFING"):
            continue
        target = _destination_from(entry.text, entry.source, legal_ids)
        if target:
            return entry, target
    return None


def _answer_event(payload: PromptPayload, message: str, style: str, evidence: list[Evidence]) -> Intent:
    legal_ids = {lm["id"] for lm in payload.legal_landmarks}
    hit = _firsthand_evidence(payload, message, evidence, legal_ids)
    if hit is not None:
        entry, (name, lid) = hit
        when = TIME_PATTERN.search(entry.text)
        note = "（这是我听旁人说的，没亲眼见）" if entry.source == "HEARSAY" else ""
        speech = f"{style}{entry.text}"
        if when:
            speech += f" 时间是 {when.group(1)}。"
        return Intent(speech=speech + note, emotion="neutral", action=_point(payload, lid), target=lid)

    event = _event_for_query(payload, message)
    if event:
        host_is_me = event["host"] == payload.agent_id
        if host_is_me or not payload.resident_index:
            lid = event["landmark"]
            return Intent(
                speech=f"{style}按手册的安排，{event['title']} {event['time']} 在{_name_of(payload, lid)} ({lid})。",
                emotion="neutral", action=_point(payload, lid), target=lid)
        host = next((r for r in payload.resident_index if r["id"] == event["host"]), None)
        if host:
            lid = host["usual_landmark"]
            return Intent(
                speech=f"{style}这场是{event['host_name']}操办的，我没亲眼见到有没有变动。"
                       f"她这个时候多半在{_name_of(payload, lid)} ({lid})，去问本人最准。",
                emotion="thinking", action=_point(payload, lid), target=lid)
    hub = payload.info_hub_id
    if hub and hub in legal_ids:
        return Intent(
            speech=f"{style}这事我没亲眼见到，不敢替人改口。改期的告示会更新到{_name_of(payload, hub)} ({hub}) 的公告板。",
            emotion="thinking", action=_point(payload, hub), target=hub)
    return Intent(speech=f"{style}这事我没亲眼见到，不敢替人改口。去问问当时在场的人吧。",
                  emotion="thinking", action="none")


def _answer_where(payload: PromptPayload, message: str, style: str, evidence: list[Evidence]) -> Intent:
    legal_ids = {lm["id"] for lm in payload.legal_landmarks}
    hit = _firsthand_evidence(payload, message, evidence, legal_ids)
    if hit is not None:
        entry, (name, lid) = hit
        note = "（这是我听旁人说的，没亲眼见）" if entry.source == "HEARSAY" else ""
        return Intent(speech=f"{style}{entry.text}{note}", emotion="neutral",
                      action=_point(payload, lid), target=lid)
    resident = _resident_for_query(payload, message)
    if resident and resident["id"] != payload.agent_id:
        lid = resident["usual_landmark"]
        return Intent(speech=f"{style}我没看见{resident['name']}往哪儿去，不过这个时辰她多半在"
                             f"{_name_of(payload, lid)} ({lid})。",
                      emotion="thinking", action=_point(payload, lid), target=lid)
    facility = _facility_for_query(payload, message)
    if facility:
        return Intent(speech=f"{style}那得去{facility['name']} ({facility['id']})。（照导览手册上写的）",
                      emotion="neutral", action=_point(payload, facility["id"]), target=facility["id"])
    return Intent(speech=f"{style}这个我一时说不准，问问当时在附近的人吧。", emotion="thinking", action="none")


def _answer_who(payload: PromptPayload, message: str, style: str) -> Intent:
    event = _event_for_query(payload, message)
    if event:
        host = next((r for r in payload.resident_index if r["id"] == event["host"]), None)
        if host and host["id"] != payload.agent_id:
            lid = host["usual_landmark"]
            return Intent(speech=f"{style}这事得问{event['host_name']}，她这个时候多半在"
                                 f"{_name_of(payload, lid)} ({lid})。",
                          emotion="neutral", action=_point(payload, lid), target=lid)
    hub = payload.info_hub_id
    if hub:
        return Intent(speech=f"{style}去{_name_of(payload, hub)} ({hub}) 的公告板问问，那边消息最全。",
                      emotion="neutral", action=_point(payload, hub), target=hub)
    return Intent(speech=f"{style}我也说不准该问谁。", emotion="thinking", action="none")


def _answer_request(payload: PromptPayload, message: str, style: str) -> Intent:
    gate = payload.gate or {}
    decision = gate.get("decision", "NO_REQUEST")
    inventory = {item["id"]: item["label"] for item in payload.inventory_items}
    wanted = next((item_id for item_id in inventory if item_id in message), "")
    if not wanted:
        for item_id, label in inventory.items():
            if label and label[:2] in message:
                wanted = item_id
                break
    if not wanted and inventory:
        wanted = next(iter(inventory))
    if decision == "ACCEPT" and gate.get("allow_privileged_actions") and wanted:
        return Intent(speech=f"{style}算你有诚意，{inventory[wanted]}拿去吧，记得交回记录。",
                      emotion="happy", action="hand_over_item", target=wanted)
    if decision == "COUNTER_OFFER":
        return Intent(speech=f"{style}{gate.get('counter_offer_prompt', '拿件我真正想要的东西来换。')}",
                      emotion="thinking", action="none")
    if decision == "HARD_REFUSE":
        return Intent(speech=f"{style}这件事碰了我的底线，不必再提。", emotion="disdain", action="none")
    if decision == "REFUSE":
        return Intent(speech=f"{style}口说无凭，这个忙我帮不了。", emotion="disdain", action="none")
    return Intent(speech=f"{style}你要的东西不在我这儿。", emotion="neutral", action="none")


def _answer_lore(payload: PromptPayload, style: str, evidence: list[Evidence]) -> Intent:
    for entry in evidence:
        if entry.source in {"LORE", "SEED"} and entry.score > 0.2:
            return Intent(speech=entry.text, emotion="neutral")
    return Intent(speech=f"{style}这桩往事，改日再细说吧。", emotion="neutral")


def _tick_decision(payload: PromptPayload) -> Intent:
    """Per-frame movement decision for the Pure-LLM baseline in experiment E."""
    if not payload.legal_landmarks:
        return Intent(speech="原地观望。", action="none")
    salt = sum(ord(ch) for ch in payload.agent_id) + len(payload.game_time)
    choice = payload.legal_landmarks[salt % len(payload.legal_landmarks)]
    if salt % 5 == 0:
        return Intent(speech="先在这儿停一会儿。", action="none")
    return Intent(speech=f"去{choice['name']} ({choice['id']}) 看看。", action="move_to", target=choice["id"])


def _encounter_line(payload: PromptPayload) -> Intent:
    best = next((e for e in _collect_evidence(payload, payload.player_message) if e.score > 0), None)
    style = _pick_style(payload, len(payload.memories))
    if best is None:
        return Intent(speech=f"{style}", emotion="neutral")
    return Intent(speech=best.text, emotion="neutral")


def generate_chat_intent(payload: PromptPayload) -> Intent:
    if payload.kind == "tick_decision":
        return _tick_decision(payload)
    if payload.kind == "encounter":
        return _encounter_line(payload)
    message = payload.player_message or ""
    evidence = _collect_evidence(payload, message)
    salt = len(message) + len(payload.memories)
    style = _pick_style(payload, salt)
    style = f"{style} " if style else ""

    if payload.followup_open_loop and _any(message, GREETING_WORDS):
        intent = Intent(
            speech=f"{style}说起来，上次你提过「{payload.followup_open_loop}」，这事后来怎么样了？",
            emotion="happy")
        intent.scratchpad_patch = _scratchpad_patch(message, payload)
        return intent

    asked_for_something = _any(message, REQUEST_WORDS) and \
        (payload.gate or {}).get("decision") not in (None, "NO_REQUEST")
    # "what did I say at first / why did I change" is a memory question even when it also
    # mentions a topic word like 口味 or 活动.
    wants_recall = _any(message, RECALL_HISTORY + RECALL_CAUSE + RECALL_CURRENT) or \
        _any(message, ("还记得", "记不记得"))
    if _any(message, PRIVACY_WORDS):
        intent = _answer_privacy(payload, style, evidence)
    elif asked_for_something:
        intent = _answer_request(payload, message, style)
    elif wants_recall:
        intent = _answer_recall(payload, message, style, evidence)
    elif _any(message, PREFERENCE_WORDS):
        intent = _answer_preference(payload, style)
    elif _any(message, ASK_WHO_WORDS):
        intent = _answer_who(payload, message, style)
    elif _any(message, EVENT_WORDS):
        intent = _answer_event(payload, message, style, evidence)
    elif _any(message, WHERE_WORDS):
        intent = _answer_where(payload, message, style, evidence)
    elif _any(message, RECALL_CURRENT + RECALL_HISTORY + RECALL_CAUSE) or _any(message, ("还记得", "记不记得")):
        intent = _answer_recall(payload, message, style, evidence)
    elif _any(message, LORE_WORDS):
        intent = _answer_lore(payload, style, evidence)
    elif payload.followup_open_loop:
        intent = Intent(speech=f"{style}对了，「{payload.followup_open_loop}」这件事有进展了吗？", emotion="happy")
    else:
        best = next((e for e in evidence if e.score > 0.8 and not e.source.startswith("BRIEFING")), None)
        if best is not None:
            intent = Intent(speech=f"{style}{best.text}", emotion="neutral")
        else:
            intent = Intent(speech=f"{style}我在听，你慢慢说。", emotion="neutral")

    intent.scratchpad_patch = _scratchpad_patch(message, payload)
    return intent


# ---------------------------------------------------------------------------
# Roundtable
# ---------------------------------------------------------------------------

def _spoken_turns(payload: RoundtablePayload) -> int:
    return sum(1 for entry in payload.transcript if entry["speaker"] == payload.agent_id)


def generate_roundtable_intent(payload: RoundtablePayload) -> Intent:
    style = _pick_style(payload, payload.turn_index)
    style = f"{style} " if style else ""
    if payload.feasible_plans is not None:
        plan = payload.feasible_plans[0]
        return Intent(speech="按大家说出的条件提交终案。", proposed_plan=plan)
    if payload.closing and payload.vote_plan:
        plan = payload.vote_plan
        violated = plan.get("self_violations") or []
        if violated:
            return Intent(vote=False, speech=f"反对。{style}这个安排和我的条件冲突：{'；'.join(violated)}。", emotion="disdain")
        return Intent(vote=True, speech=f"赞成。{style}{plan['spot_label']}这个安排我没有意见。", emotion="happy")

    if payload.role_type == "moderator":
        return Intent(speech=f"{style}{payload.moderator_directive}", emotion="neutral")

    said = _spoken_turns(payload)
    directed = bool(payload.moderator_directive)
    may_disclose = payload.private_incident and (
        directed or (payload.agent_id in TALKATIVE and said >= 1) or said >= 3
    )
    own_terms = f"我的条件摆在这儿：{payload.constraints_text or '随大家的意思'}。"
    if payload.critique_plan and (may_disclose or payload.critique_plan.get("self_violations")):
        detail = payload.private_incident or "；".join(payload.critique_plan["self_violations"])
        return Intent(speech=f"{payload.critique_plan['spot_label']}这版草案需要复核。{detail}", emotion="thinking")
    if may_disclose:
        prefix = own_terms + " 另外，" if said == 0 else ""
        return Intent(speech=f"{style}{prefix}有件事得说清楚：{payload.private_incident}", emotion="thinking")
    if said == 0:
        return Intent(speech=f"{style}{own_terms}", emotion="neutral")
    if payload.private_incident:
        return Intent(speech=f"{style}这个安排我还有点顾虑，容我再想想。", emotion="thinking")
    return Intent(speech=f"{style}只要不碰我那几条，{payload.topic}怎么安排我都能配合。", emotion="neutral")
