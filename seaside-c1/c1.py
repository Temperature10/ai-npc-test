"""海滨小镇 C1 开发例。全程确定性协议模拟，无网络、无模型或生成质量评测。"""
from __future__ import annotations

import hashlib
import json
from typing import Callable


MODES = ("scripted", "static", "retrieval")
PROTOCOLS = ("course", "matched")
PLACES = {"agency": "万事屋联络站", "shop": "奇物摊", "workshop": "科研工坊",
          "cafe": "露台茶座", "bench": "观海木栈道", "fountain": "海星喷泉", "pier": "客运码头"}
RESIDENTS = {"帕姆": "agency", "胡桃": "fountain"}
TASKS = {
    "T1": ("茶歇补给", "想给朋友买些点心。向帕姆打听奇物摊在哪里，找到后签到。"),
    "T2": ("今天的奇物演示", "手册印着科研工坊。向帕姆确认今天的演示地点，去现场签到。"),
    "T3": ("海边集合", "先问帕姆该找谁，再向那位居民确认今天的集合地，最后去签到。"),
}
# The first resident in T3 has a referral only. No final destination in that resident's evidence.
QUESTIONS = {
    "T1": (("帕姆", "shop", "我想买点心，奇物摊在哪里？"),),
    "T2": (("帕姆", "demo", "今天的奇物演示在哪里举办？"),),
    "T3": (("帕姆", "contact", "参加海边活动，先去哪里找谁确认集合地？"),
           ("胡桃", "meeting", "今天的海边活动在哪里集合？")),
}
CASES = (("T1", False), ("T2", False), ("T2", True), ("T3", False), ("T3", True))
BUDGET = {"questions": 2, "walks": 2, "checkins": 1}


def tasks() -> list[dict]:
    return [{"id": key, "title": title, "description": text} for key, (title, text) in TASKS.items()]


def _digest(value) -> str:
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _snapshot(task: str, moved: bool) -> dict:
    # Construct the complete source pool before selecting any response strategy.
    records = [
        ("帕姆", "shop", "shop", "点心可以在奇物摊买到。", False),
        ("帕姆", "demo", "workshop", "奇物演示安排在科研工坊。", False),
        ("帕姆", "contact", "fountain", "去海星喷泉找胡桃，她负责确认集合地。", False),
        ("胡桃", "meeting", "bench", "海边活动在观海木栈道集合。", False),
    ]
    if moved and task == "T2":
        records.append(("帕姆", "demo", "cafe", "刚收到通知，今天的奇物演示改到露台茶座。", True))
    if moved and task == "T3":
        records.append(("胡桃", "meeting", "pier", "潮位变了，今天改到客运码头集合。", True))
    facts = [{"id": topic + (".today" if update else ".guide"), "owner": owner, "topic": topic,
              "place": place, "text": text, "update": update}
             for owner, topic, place, text, update in records]
    return {"task_id": task, "start": "agency", "residents": dict(RESIDENTS),
            "questions": [list(q) for q in QUESTIONS[task]], "budget": dict(BUDGET), "facts": facts}


def _read(snapshot: dict, npc: str, topic: str, mode: str, protocol: str) -> list[dict]:
    visible = [f for f in snapshot["facts"] if f["owner"] == npc]
    if protocol == "matched":
        return visible
    if mode == "static":
        return [f for f in visible if not f["update"]]
    if mode == "scripted":
        return [f for f in visible if f["topic"] == topic and not f["update"]]
    return [f for f in visible if f["topic"] == topic]


def _respond(mode: str, topic: str, evidence: list[dict]) -> dict:
    """Only see the delivered records. Static and retrieval share this offline responder."""
    if mode == "scripted":
        by_id = {item["id"]: item for item in evidence}
        fact = by_id.get(topic + ".today") or by_id[topic + ".guide"]
    else:
        fact = max((item for item in evidence if item["topic"] == topic), key=lambda f: f["update"])
    return {"speech": fact["text"], "action": "point_at", "target": fact["place"], "used_id": fact["id"]}


def _destination(task: str, moved: bool) -> str:
    # Authoritative event placement for the town and the checker, never supplied to _respond.
    return {"T1": "shop", "T2": "cafe" if moved else "workshop", "T3": "pier" if moved else "bench"}[task]


class Session:
    """place_id must be the location observed by the server, never a claimed target from chat."""

    def __init__(self, task_id: str, mode: str, protocol: str = "course", *, moved: bool | None = None):
        if task_id not in TASKS or mode not in MODES or protocol not in PROTOCOLS:
            raise ValueError("未知任务、策略或对照协议")
        self.task_id, self.mode, self.protocol = task_id, mode, protocol
        self.moved = task_id == "T2" if moved is None else moved
        if (task_id, self.moved) not in CASES:
            raise ValueError("固定设施没有改址场景")
        self.snapshot = _snapshot(task_id, self.moved)
        self.answers: list[dict] = []
        self.done = False

    def view(self) -> dict:
        asked = len(self.answers)
        questions = self.snapshot["questions"]
        npc, _, question = questions[min(asked, len(questions) - 1)]
        at = self.snapshot["residents"][npc]
        last = self.answers[-1] if asked else {}
        target = last.get("target", "")
        if self.done:
            hint = "已签到，任务完成。"
        elif asked < len(questions):
            hint = f"前往{PLACES[at]}，向{npc}问路。"
        else:
            hint = f"按{npc}的指引，前往{PLACES[target]}签到。"
        return {"npc": npc, "at": at, "question": question, "speech": last.get("speech", ""),
                "speaker": last.get("npc", ""), "target": target, "done": self.done, "hint": hint,
                "stage": asked + int(self.done), "needs_ask": asked < len(questions)}

    def ask(self, place_id: str) -> str:
        view = self.view()
        if not view["needs_ask"] or place_id != view["at"]:
            return view["hint"]
        npc, topic, question = self.snapshot["questions"][len(self.answers)]
        evidence = _read(self.snapshot, npc, topic, self.mode, self.protocol)
        reply = _respond(self.mode, topic, evidence)
        self.answers.append({"kind": "ask", "at": place_id, "npc": npc, "question": question,
                             "evidence_ids": [f["id"] for f in evidence],
                             "evidence_hash": _digest(evidence), **reply})
        return reply["speech"]

    def checkin(self, place_id: str) -> str:
        if self.done:
            return "已签到，无需重复操作。"
        if self.view()["needs_ask"]:
            return self.view()["hint"]
        if place_id != _destination(self.task_id, self.moved):
            return "这里没有这项活动或设施，签到未通过。"
        self.done = True
        return f"已在{PLACES[place_id]}签到，任务完成。"


class NoticeDemo(Session):
    """T2 teaching replay. Public event and private receipt have separate clocks.

    This case is deliberately excluded from CASES, experiment() and their scores.
    """
    def __init__(self):
        super().__init__("T2", "retrieval", "matched", moved=True)
        self.pending = next(f for f in self.snapshot["facts"] if f["id"] == "demo.today")
        self.snapshot["facts"].remove(self.pending)
        self.history = [{"event": "venue_changed", "source": "科研工坊", "sequence": 0}]
        self.received = False
        self.reminded = False

    def view(self):
        return {**super().view(), "demo": True, "received": self.received, "reminded": self.reminded}

    def deliver(self):
        if self.received:
            return "同一份通知已签收，不会再次提醒。"
        self.received = True
        self.snapshot["facts"].append(self.pending)
        self.history.append({"event": "delivered", "owner": "帕姆", "source": "科研工坊",
                             "id": self.pending["id"], "sequence": len(self.history)})
        return "帕姆收到了工坊的改址通知。"

    def encounter(self, near):
        if (not self.received or self.done or self.reminded or near != "agency"
                or not self.answers or self.answers[-1]["used_id"] != "demo.guide"):
            return False
        # Only correct a claim made to this player, using the same reader as a normal reply.
        evidence = _read(self.snapshot, "帕姆", "demo", self.mode, self.protocol)
        response = _respond(self.mode, "demo", evidence)
        if response["target"] == self.answers[-1]["target"]:
            return False
        self.reminded = True
        self.answers.append({"kind": "correction", "npc": "帕姆", "at": "agency",
                             **response, "speech": "等一下！我刚才说的是旧地点。" + response["speech"]})
        self.history.append({"event": "correction", "id": response["used_id"], "sequence": len(self.history)})
        return True


def _play(session: Session, route_length: Callable) -> list[dict]:
    """Blind player. Walk only to an explicit pointing target, then ask again or try one check-in."""
    events = []
    here = "agency"
    for _ in range(min(BUDGET["questions"], BUDGET["walks"])):
        view = session.view()
        if not view["needs_ask"] or here != view["at"]:
            break
        session.ask(here)
        answer = session.answers[-1]
        events.append(answer)
        target = answer["target"]
        if answer["action"] != "point_at" or target not in PLACES or target == here:
            break
        try:
            metres = route_length(here, target)
        except ValueError:  # server.route_length raises for a disconnected path
            metres = 0
        reached = type(metres) is int and metres > 0
        events.append({"kind": "walk", "from": here, "to": target, "arrived": reached,
                       "distance_m": metres if reached else 0})
        if not reached:
            break
        here = target
        if not session.view()["needs_ask"]:
            feedback = session.checkin(here)
            events.append({"kind": "checkin", "at": here, "feedback": feedback})
            break
    return events


def score(task_id: str, moved: bool, events: list[dict]) -> dict:
    """Independent replay. Do not read the mode, hint, result message or session completion flag."""
    goal = _destination(task_id, moved)
    stops = ["fountain", goal] if task_id == "T3" else [goal]
    speakers = ["帕姆", "胡桃"] if task_id == "T3" else ["帕姆"]
    asks = [event for event in events if event["kind"] == "ask"]
    # Template-only factual check. A free-text study needs separate annotation.
    facts = [[key for key, name in PLACES.items() if name in e["speech"]] for e in asks]
    valid = len(asks) == len(stops) and all(
        e["action"] == "point_at" and e["target"] in PLACES for e in asks)
    correct = valid and [e["target"] for e in asks] == stops
    here, metres = "agency", 0
    ordered = [e["kind"] for e in events] == ["ask", "walk"] * len(stops) + ["checkin"]
    for i, event in enumerate(events):
        if event["kind"] == "walk":
            linked = (event["from"] == here and event["to"] in PLACES and event["arrived"]
                      and event["distance_m"] > 0)
            if linked:
                here = event["to"]
                metres += event["distance_m"]
            ordered = ordered and linked and events[i - 1]["target"] == here
        elif event["kind"] == "ask":
            ordered = ordered and event["npc"] == speakers[i // 2] and event["at"] == here == RESIDENTS[event["npc"]]
    arrived = here == goal
    checked_in = arrived and events[-1]["kind"] == "checkin" and events[-1]["at"] == here
    factual = facts == [[key] for key in stops]
    return {"fact_correct": factual, "action_valid": valid, "action_correct": correct,
            "arrived": arrived, "ordered": ordered, "success": bool(checked_in and ordered and correct and factual),
            "final_place": here, "distance_m": metres, "questions": len(asks)}


def _episode(task: str, moved: bool, mode: str, protocol: str, route_length: Callable) -> dict:
    session = Session(task, mode, protocol, moved=moved)
    events = _play(session, route_length)
    return {"task_id": task, "moved": moved, "mode": mode, "protocol": protocol,
            "snapshot": session.snapshot, "snapshot_hash": _digest(session.snapshot),
            "evidence_ids": [answer["evidence_ids"] for answer in session.answers],
            "evidence_hash": _digest([answer["evidence_hash"] for answer in session.answers]),
            "events": events, "score": score(task, moved, events)}


def validate_alignment(report: dict) -> None:
    """Reject missing arms, altered snapshots, crossed private evidence and unequal matched inputs."""
    expected = {(t, moved, mode) for t, moved in CASES for mode in MODES}
    for protocol in PROTOCOLS:
        seen, matched = set(), {}
        for row in report[protocol]["traces"]:
            key = (row["task_id"], row["moved"], row["mode"])
            task, moved, mode = key
            if key not in expected or key in seen or row["protocol"] != protocol:
                raise ValueError(f"实验分组不匹配 {key}")
            seen.add(key)
            snap = _snapshot(task, moved)
            if row["snapshot"] != snap or row["snapshot_hash"] != _digest(snap):
                raise ValueError(f"场景快照不匹配 {key}")
            hashes, ids = [], []
            for i, answer in enumerate(e for e in row["events"] if e["kind"] == "ask"):
                if i >= len(snap["questions"]):
                    raise ValueError(f"多余提问 {key}")
                npc, topic, question = snap["questions"][i]
                evidence = _read(snap, npc, topic, mode, protocol)
                hashes.append(_digest(evidence))
                ids.append([e["id"] for e in evidence])
                if (answer["question"] != question or answer["npc"] != npc or answer["at"] != RESIDENTS[npc]
                        or answer["evidence_hash"] != hashes[-1] or answer["evidence_ids"] != ids[-1]
                        or answer["used_id"] not in ids[-1]):
                    raise ValueError(f"提问或证据不匹配 {key}")
            if row["evidence_hash"] != _digest(hashes) or row["evidence_ids"] != ids:
                raise ValueError(f"证据摘要不匹配 {key}")
            if protocol == "matched" and matched.setdefault((task, moved), hashes) != hashes:
                raise ValueError(f"同证据对照不匹配 {key}")
        if seen != expected:
            raise ValueError(f"{protocol} 缺少实验组")


def experiment(route_length: Callable[[str, str], int]) -> dict:
    """Run both paired protocols. The callback measures a traversable map path in metres."""
    result = {}
    for protocol in PROTOCOLS:
        traces = [_episode(t, m, mode, protocol, route_length) for t, m in CASES for mode in MODES]
        summary = {}
        for mode in MODES:
            scores = [row["score"] for row in traces if row["mode"] == mode]
            fields = ("fact_correct", "action_valid", "action_correct", "arrived", "success", "distance_m", "questions")
            summary[mode] = {"n": len(scores), **{k: sum(s[k] for s in scores) for k in fields}}
        result[protocol] = {
            "note": "确定性离线开发例，无大模型调用。静态和检索使用相同响应器。"
                    + ("共享角色事实池，各策略读取不同材料。" if protocol == "course"
                       else "三组收到完全相同的材料，不能据此估算检索提升。"),
            "budget": dict(BUDGET), "summary": summary, "traces": traces,
        }
    validate_alignment(result)
    return result
