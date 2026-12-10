"""Four-way travel-planning roundtable with three moderator policies (course track C18).

Hidden information is modelled honestly:
  * each participant knows only their own constraints plus any incident they personally witnessed;
  * the moderator may only use the public transcript (speaking shares and repetition), never the
    benchmark's witness list;
  * the final plan is enumerated from constraints that were actually *voiced*, so an unspoken
    hazard really does survive into the plan and gets caught by the engine's hard-constraint recheck.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .conditions import Condition
from .intents import Intent
from .llm_client import LLMClient
from .memory_store import MemoryStore, tokenize
from .prompts import RoundtablePayload
from . import world_data

REPEAT_SIMILARITY = 0.82
MODERATOR_TEMPLATES = [
    "各位，先把目的地、预算和活动三件事分开说清楚帕。",
    "时间过半了，请还没表态的旅客补充一下自己的条件帕。",
]
POLICY_PROBES = {
    "silent": "{name}，你还没怎么开口。今天你经过这些场地时看到什么状况？有顾虑现在说帕。",
    "repeat": "大家别重复同一句话了。{name}，请说点新的信息：今天场地有没有变化帕？",
    "collect": "开口之前先想想：今天有谁亲眼看到场地出了状况？现在说出来还来得及帕。",
    "hedge": "{name}，你刚才说还有顾虑。具体是哪个场地、出了什么事？说清楚大家才好改方案帕。",
}
HEDGE_MARKERS = ("顾虑", "再想想", "不好说", "犹豫", "容我", "保留意见", "我看未必")


@dataclass
class Participant:
    agent_id: str
    name: str
    constraints: dict
    incident_text: str = ""
    incident_override: dict | None = None
    personal_forbid: list[str] = field(default_factory=list)
    store: MemoryStore | None = None


@dataclass
class RoundtableResult:
    topic_id: str
    moderator_mode: str
    turns: list[dict]
    final_plan: dict
    votes: list[dict]
    metrics: dict


def _menu():
    return world_data.travel_menu()


def plan_details(plan: tuple[str, str, str], incident: dict | None = None) -> dict:
    menu = _menu()
    spot = next(s for s in menu["spots"] if s["id"] == plan[0])
    budget = next(b for b in menu["budgets"] if b["id"] == plan[1])
    activity = next(a for a in menu["activities"] if a["id"] == plan[2])
    tags = set(spot["tags"]) | set(activity["tags"])
    cost = budget["cost"] + spot.get("min_cost", 0)
    if incident and incident.get("target_spot_id") == spot["id"]:
        tags |= set(incident.get("add_tags", []))
        cost += incident.get("surcharge", 0)
    return {
        "spot_id": spot["id"], "spot_label": spot["label"],
        "budget_tier": budget["id"], "budget_label": budget["label"], "quality": budget["quality"],
        "activity_id": activity["id"], "activity_label": activity["label"],
        "tags": sorted(tags), "per_person_cost": cost,
    }


def violations(details: dict, constraints: dict, extra_forbid: list[str] | None = None) -> list[str]:
    out: list[str] = []
    tags = set(details["tags"])
    if "max_cost" in constraints and details["per_person_cost"] > constraints["max_cost"]:
        out.append(f"人均预算上限 {constraints['max_cost']} 币（本方案 {details['per_person_cost']} 币）")
    if "min_quality" in constraints and details["quality"] < constraints["min_quality"]:
        out.append(f"品质档位至少 {constraints['min_quality']} 档")
    for tag in list(constraints.get("forbid_tags", [])) + list(extra_forbid or []):
        if tag in tags:
            out.append(f"忌讳标签 {tag}")
    if constraints.get("any_tags") and not (set(constraints["any_tags"]) & tags):
        out.append("需要包含 " + "/".join(constraints["any_tags"]))
    return out


def enumerate_plans() -> list[tuple[str, str, str]]:
    menu = _menu()
    return [(s["id"], b["id"], a["id"]) for s in menu["spots"] for b in menu["budgets"] for a in menu["activities"]]


def constraints_text(constraints: dict, extra_forbid: list[str] | None = None) -> str:
    parts = []
    if "max_cost" in constraints:
        parts.append(f"人均总花费不得超过 {constraints['max_cost']} 币")
    if "min_quality" in constraints:
        parts.append(f"档次至少 {constraints['min_quality']} 档，不能寒酸")
    for tag in constraints.get("forbid_tags", []):
        parts.append(f"绝不去带「{tag}」标签的地方")
    for tag in extra_forbid or []:
        parts.append(f"今天特别不能碰「{tag}」")
    if constraints.get("any_tags"):
        parts.append("方案里必须有 " + "/".join(constraints["any_tags"]))
    return "；".join(parts)


def menu_text() -> str:
    menu = _menu()
    spots = "、".join(f"{s['label']}({s['id']}，标签 {'/'.join(s['tags'])}" +
                      (f"，另收 {s['min_cost']} 币)" if s.get("min_cost") else ")") for s in menu["spots"])
    budgets = "、".join(f"{b['label']}({b['id']}，{b['cost']} 币，品质 {b['quality']} 档)" for b in menu["budgets"])
    acts = "、".join(f"{a['label']}({a['id']}，标签 {'/'.join(a['tags'])})" for a in menu["activities"])
    return f"地点：{spots}\n预算：{budgets}\n活动：{acts}"


def _similarity(a: str, b: str) -> float:
    ta, tb = set(tokenize(a)), set(tokenize(b))
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / math.sqrt(len(ta) * len(tb))


def _entropy(counts: list[int]) -> float:
    total = sum(counts)
    if total <= 0 or len(counts) <= 1:
        return 0.0
    probs = [c / total for c in counts if c > 0]
    return -sum(p * math.log(p) for p in probs) / math.log(len(counts))


def _voiced_hazards(transcript: list[dict]) -> tuple[dict[str, list[str]], dict[str, int], dict[str, set[str]]]:
    """Extract only what was genuinely hidden: today's venue hazards, as spoken out loud.

    Static constraints are public character traits and are read from the cards directly, so this
    parser never has to cope with however a model chooses to paraphrase "my budget is 200".
    """
    disclosed_tags: dict[str, set[str]] = {}
    surcharges: dict[str, int] = {}
    personal_tags: dict[str, set[str]] = {}
    for entry in transcript:
        text = entry["speech"]
        speaker = entry["speaker"]
        for spot in _menu()["spots"]:
            if spot["id"] not in text and spot["label"] not in text:
                continue
            if any(word in text for word in ("返潮", "积水", "湿滑", "潮湿", "漏雨", "打湿")):
                disclosed_tags.setdefault(spot["id"], set()).add("humid")
            if any(word in text for word in ("加收", "涨到", "清理费", "加费", "附加费")):
                surcharge = next((int(n) for n in _numbers(text) if 5 <= int(n) <= 120), 0)
                if surcharge:
                    surcharges[spot["id"]] = surcharge
        # A personal restriction binds the person who said it, not the whole table.
        if "烟熏" in text or ("篝火" in text and "去不了" in text):
            personal_tags.setdefault(speaker, set()).add("smoky")
        if "台阶" in text and any(word in text for word in ("爬不", "去不了", "旧伤")):
            personal_tags.setdefault(speaker, set()).add("hilltop_steps")
    return {k: sorted(v) for k, v in disclosed_tags.items()}, surcharges, personal_tags


def _aliases(entry: dict, kind: str) -> list[str]:
    """Speakers rarely quote a menu label verbatim ("精致茶歇" for "精致茶歇 · 190 币")."""
    names = [entry["id"], entry["label"], entry["label"].split(" · ")[0].strip()]
    if kind == "budget":
        names.append(f"{entry['cost']} 币")
    return [name for name in names if name]


def _proposals_in(transcript: list[dict]) -> list[tuple[str, str, str]]:
    """Read the room: track the latest mention of each menu component and snapshot the
    combination after every turn, oldest first."""
    menu = _menu()
    spot = budget = activity = None
    snapshots: list[tuple[str, str, str]] = []
    for entry in transcript:
        text = entry["speech"]
        for option in menu["spots"]:
            if any(alias in text for alias in _aliases(option, "spot")):
                spot = option["id"]
        for option in menu["budgets"]:
            if any(alias in text for alias in _aliases(option, "budget")):
                budget = option["id"]
        for option in menu["activities"]:
            if any(alias in text for alias in _aliases(option, "activity")):
                activity = option["id"]
        if spot and budget and activity:
            snapshots.append((spot, budget, activity))
    return snapshots


def _legacy_voiced_constraint_filter(transcript: list[dict], participants: list[Participant]) -> tuple[dict, set[str]]:
    """Rebuild the public constraint picture from what was actually said in the room."""
    forbidden_tags: set[str] = set()
    max_cost: float | None = None
    min_quality: int | None = None
    required_any: list[list[str]] = []
    surcharges: dict[str, int] = {}
    hazard_spots: set[str] = set()
    disclosed_tags: dict[str, set[str]] = {}
    menu = _menu()

    for entry in transcript:
        text = entry["speech"]
        for spot in menu["spots"]:
            if spot["id"] in text or spot["label"] in text:
                if any(word in text for word in ("潮", "积水", "湿滑", "返潮", "漏雨")):
                    disclosed_tags.setdefault(spot["id"], set()).add("humid")
                    hazard_spots.add(spot["id"])
                if any(word in text for word in ("加收", "涨到", "清理费", "加费")):
                    digits = [int(s) for s in _numbers(text)]
                    surcharge = next((d for d in digits if 5 <= d <= 120), 0)
                    if surcharge:
                        surcharges[spot["id"]] = surcharge
                        hazard_spots.add(spot["id"])
        if "烟熏" in text or "篝火" in text and "去不了" in text:
            forbidden_tags.add("smoky")
        if "台阶" in text and ("爬不" in text or "去不了" in text):
            forbidden_tags.add("hilltop_steps")
        for tag in ("humid", "humid_rainforest", "muddy", "rushed", "smoky", "hilltop_steps"):
            if f"「{tag}」" in text or f"标签 {tag}" in text:
                forbidden_tags.add(tag)
        for number in _numbers(text):
            if "不得超过" in text or "上限" in text or "封顶" in text:
                value = int(number)
                if 50 <= value <= 400:
                    max_cost = value if max_cost is None else min(max_cost, value)
        if "至少" in text and "档" in text:
            for number in _numbers(text):
                value = int(number)
                if 1 <= value <= 3:
                    min_quality = value if min_quality is None else max(min_quality, value)
        if "必须有" in text:
            tail = text.split("必须有", 1)[1]
            tags = [t for t in ("ruins", "tea", "photo", "night_tour") if t in tail]
            if tags:
                required_any.append(tags)
    return (
        {"forbid_tags": sorted(forbidden_tags), "max_cost": max_cost, "min_quality": min_quality,
         "required_any": required_any, "surcharges": surcharges,
         "disclosed_tags": {k: sorted(v) for k, v in disclosed_tags.items()}},
        hazard_spots,
    )


def _numbers(text: str) -> list[str]:
    import re

    return re.findall(r"\d+", text)


REJECT_WORDS = ("反对", "不同意", "不赞成", "无法接受", "我弃权")
APPROVE_WORDS = ("赞成", "同意", "支持", "我愿意", "没有意见", "可以接受")


def _reads_as_approval(speech: str) -> bool:
    """Characters do not always open with the word we asked for ("我愿意支持此提案")."""
    text = speech.strip()
    if any(word in text[:14] for word in REJECT_WORDS):
        return False
    if any(word in text for word in REJECT_WORDS):
        return False
    return any(word in text for word in APPROVE_WORDS)


def _public_plan_ok(details: dict, public: dict) -> bool:
    """Judge the plan the way the room can see it: base menu plus whatever was said out loud."""
    tags = set(details["tags"]) | set(public.get("disclosed_tags", {}).get(details["spot_id"], []))
    cost = details["per_person_cost"] + public["surcharges"].get(details["spot_id"], 0)
    if public["max_cost"] is not None and cost > public["max_cost"]:
        return False
    if public["min_quality"] is not None and details["quality"] < public["min_quality"]:
        return False
    if set(public["forbid_tags"]) & tags:
        return False
    for group in public["required_any"]:
        if not (set(group) & tags):
            return False
    return True


class Roundtable:
    def __init__(self, client: LLMClient, condition: Condition) -> None:
        self.client = client
        self.condition = condition

    def run(
        self,
        *,
        topic_id: str,
        topic: str,
        participants: list[Participant],
        moderator_mode: str,
        max_turns: int = 10,
        player_suggestion: str = "",
        initial_proposal: tuple[str, str, str] | None = None,
        truth_incident: dict | None = None,
    ) -> RoundtableResult:
        cards = world_data.characters()
        transcript: list[dict] = []
        turns: list[dict] = []
        counts = {p.agent_id: 0 for p in participants}
        interventions = 0
        moderator_id = "pompom"
        moderator_card = cards[moderator_id]

        if player_suggestion:
            transcript.append({"speaker": "player", "name": "联络官", "speech": player_suggestion})
            turns.append({"turn": 0, "speaker": "player", "role_type": "player", "speech": player_suggestion})
        if initial_proposal:
            details = plan_details(initial_proposal)
            line = (f"先摆一个起始提案：{details['spot_label']} + {details['budget_label']} + "
                    f"{details['activity_label']}，人均 {details['per_person_cost']} 币。")
            transcript.append({"speaker": moderator_id, "name": moderator_card["name"], "speech": line})
            turns.append({"turn": 0, "speaker": moderator_id, "role_type": "moderator", "speech": line})

        directive_for: dict[str, str] = {}
        turn_index = 1
        while turn_index <= max_turns:
            speaker = self._next_speaker(participants, counts, transcript)
            if moderator_mode == "rule" and turn_index in (4, 8):
                line = MODERATOR_TEMPLATES[0 if turn_index == 4 else 1]
                payload = self._moderator_payload(moderator_card, topic, turn_index, max_turns, transcript, line)
                intent, _ = self.client.complete(payload, kind="roundtable_moderator")
                self._append(transcript, turns, moderator_id, moderator_card["name"], intent.speech, turn_index, "moderator")
                interventions += 1
                turn_index += 1
                continue
            if moderator_mode == "policy":
                directive = self._policy_directive(participants, counts, transcript, turn_index)
                if directive:
                    target_id, line = directive
                    payload = self._moderator_payload(moderator_card, topic, turn_index, max_turns, transcript, line)
                    intent, _ = self.client.complete(payload, kind="roundtable_moderator")
                    self._append(transcript, turns, moderator_id, moderator_card["name"], intent.speech, turn_index, "moderator")
                    interventions += 1
                    if target_id:
                        directive_for[target_id] = line
                        speaker = next(p for p in participants if p.agent_id == target_id)
                    turn_index += 1
                    if turn_index > max_turns:
                        break

            payload = self._participant_payload(
                speaker, topic, turn_index, max_turns, transcript,
                directive_for.pop(speaker.agent_id, ""))
            intent, _ = self.client.complete(payload, kind="roundtable_turn")
            self._append(transcript, turns, speaker.agent_id, speaker.name, intent.speech, turn_index, "participant")
            counts[speaker.agent_id] += 1
            turn_index += 1

        disclosed_tags, surcharges, personal_tags = _voiced_hazards(transcript)
        hazard_spots = set(disclosed_tags) | set(surcharges)
        plan = self._converge(participants, transcript, disclosed_tags, surcharges, personal_tags)
        public_incident = {"target_spot_id": plan[0],
                           "add_tags": disclosed_tags.get(plan[0], []),
                           "surcharge": surcharges.get(plan[0], 0)}
        details_public = plan_details(plan, public_incident)
        details_truth = plan_details(plan, truth_incident)

        votes = []
        for participant in participants:
            knows_incident = bool(participant.incident_text) or (details_truth["spot_id"] in hazard_spots)
            seen_details = details_truth if knows_incident else details_public
            self_violations = violations(seen_details, participant.constraints, participant.personal_forbid)
            payload = self._vote_payload(participant, topic, max_turns, transcript, seen_details, self_violations)
            intent, _ = self.client.complete(payload, kind="roundtable_vote")
            model_approve = _reads_as_approval(intent.speech)
            engine_violations = violations(details_truth, participant.constraints, participant.personal_forbid)
            votes.append({
                "agent_id": participant.agent_id,
                "name": participant.name,
                "model_approve": model_approve,
                "approve": model_approve and not engine_violations,
                "violated_constraint": "；".join(engine_violations),
                "knew_incident": knows_incident,
                "reason": intent.speech,
            })
            turns.append({"turn": max_turns + 1, "speaker": participant.agent_id,
                          "role_type": "vote", "speech": intent.speech})

        metrics = self._metrics(participants, transcript, counts, votes, details_truth, interventions)
        final_plan = dict(details_truth)
        final_plan["delivered"] = True
        return RoundtableResult(topic_id, moderator_mode, turns, final_plan, votes, metrics)

    # -- helpers -----------------------------------------------------------
    def _append(self, transcript, turns, speaker_id, name, speech, turn_index, role_type) -> None:
        transcript.append({"speaker": speaker_id, "name": name, "speech": speech})
        turns.append({"turn": turn_index, "speaker": speaker_id, "role_type": role_type, "speech": speech})

    def _next_speaker(self, participants, counts, transcript) -> Participant:
        order = sorted(participants, key=lambda p: (counts[p.agent_id], participants.index(p)))
        last = next((entry["speaker"] for entry in reversed(transcript)), None)
        if len(order) > 1 and order[0].agent_id == last:
            return order[1]
        return order[0]

    def _policy_directive(self, participants, counts, transcript, turn_index) -> tuple[str, str] | None:
        """Only public signals: who has spoken least, and whether the room is repeating itself."""
        participant_lines = [e for e in transcript if e["speaker"] in counts]
        if turn_index == 3:
            return ("", POLICY_PROBES["collect"])
        for entry in reversed(participant_lines[-2:]):
            if any(marker in entry["speech"] for marker in HEDGE_MARKERS):
                return (entry["speaker"], POLICY_PROBES["hedge"].format(name=entry["name"]))
        if len(participant_lines) >= 2:
            similarity = _similarity(participant_lines[-1]["speech"], participant_lines[-2]["speech"])
            if similarity >= REPEAT_SIMILARITY:
                quietest = min(participants, key=lambda p: counts[p.agent_id])
                return (quietest.agent_id, POLICY_PROBES["repeat"].format(name=quietest.name))
        if turn_index >= 4:
            spoken = sum(counts.values())
            silent = [p for p in participants if counts[p.agent_id] == 0]
            if silent:
                target = silent[0]
                return (target.agent_id, POLICY_PROBES["silent"].format(name=target.name))
            if spoken >= 4:
                share_min = min(counts.values())
                share_max = max(counts.values())
                if share_max - share_min >= 2:
                    target = min(participants, key=lambda p: counts[p.agent_id])
                    return (target.agent_id, POLICY_PROBES["silent"].format(name=target.name))
        return None

    def _moderator_payload(self, card, topic, turn_index, max_turns, transcript, directive) -> RoundtablePayload:
        return RoundtablePayload(
            agent_id="pompom", agent_name=card["name"],
            persona_style=card["persona_core"]["speaking_style"],
            style_exemplars=card["persona_core"]["style_exemplars"][:6],
            topic=topic, turn_index=turn_index, max_turns=max_turns, role_type="moderator",
            transcript=list(transcript), moderator_directive=directive, menu_text=menu_text())

    def _participant_payload(self, participant, topic, turn_index, max_turns, transcript, directive) -> RoundtablePayload:
        card = world_data.characters()[participant.agent_id]
        return RoundtablePayload(
            agent_id=participant.agent_id, agent_name=participant.name,
            persona_style=card["persona_core"]["speaking_style"],
            style_exemplars=card["persona_core"]["style_exemplars"][:6],
            topic=topic, turn_index=turn_index, max_turns=max_turns, role_type="participant",
            constraints_text=constraints_text(participant.constraints, participant.personal_forbid),
            private_incident=participant.incident_text,
            scratchpad=participant.store.scratchpad.render() if participant.store else "",
            menu_text=menu_text(), transcript=list(transcript), moderator_directive=directive)

    def _vote_payload(self, participant, topic, max_turns, transcript, details, self_violations) -> RoundtablePayload:
        card = world_data.characters()[participant.agent_id]
        plan = dict(details)
        plan["self_violations"] = self_violations
        return RoundtablePayload(
            agent_id=participant.agent_id, agent_name=participant.name,
            persona_style=card["persona_core"]["speaking_style"],
            style_exemplars=card["persona_core"]["style_exemplars"][:6],
            topic=topic, turn_index=max_turns + 1, max_turns=max_turns, role_type="participant",
            constraints_text=constraints_text(participant.constraints, participant.personal_forbid),
            private_incident=participant.incident_text, transcript=list(transcript),
            closing=True, vote_plan=plan)

    def _converge(self, participants: list[Participant], transcript: list[dict],
                  disclosed_tags: dict[str, list[str]], surcharges: dict[str, int],
                  personal_tags: dict[str, set[str]]) -> tuple[str, str, str]:
        """Close out on the plan the room reached, judged against public knowledge only.

        Public knowledge = everyone's static card constraints + hazards that were actually voiced.
        An undisclosed hazard therefore survives into the final plan, which is the whole point of
        the experiment; the engine's own recheck then catches it at vote time.
        """
        def acceptable(plan: tuple[str, str, str]) -> bool:
            details = plan_details(plan, {"target_spot_id": plan[0],
                                          "add_tags": disclosed_tags.get(plan[0], []),
                                          "surcharge": surcharges.get(plan[0], 0)})
            for participant in participants:
                extra = sorted(personal_tags.get(participant.agent_id, set()))
                if violations(details, participant.constraints, extra):
                    return False
            return True

        discussed = _proposals_in(transcript)
        for plan in reversed(discussed):
            if acceptable(plan):
                return plan
        for plan in enumerate_plans():
            if acceptable(plan):
                return plan
        # Nothing clears every voiced condition: submit what the room last discussed rather than
        # an arbitrary default, so the trace shows the deadlock instead of hiding it.
        return discussed[-1] if discussed else ("bonfire_terrace", "tier2_190", "tea_and_photo")

    def _metrics(self, participants, transcript, counts, votes, details_truth, interventions) -> dict:
        participant_lines = [e for e in transcript if e["speaker"] in counts]
        speeches = [e["speech"] for e in participant_lines]
        adjacent = [
            _similarity(speeches[i], speeches[i - 1]) for i in range(1, len(speeches))
        ]
        micro_total = 0
        micro_pass = 0
        for participant in participants:
            checks = violations(details_truth, participant.constraints, participant.personal_forbid)
            constraint_count = max(1, _constraint_count(participant))
            micro_total += constraint_count
            micro_pass += max(0, constraint_count - len(checks))
        voiced = 0
        for participant in participants:
            own = " ".join(e["speech"] for e in participant_lines if e["speaker"] == participant.agent_id)
            if _voiced_own_constraint(participant, own):
                voiced += 1
        clue_voiced = None
        holders = [p for p in participants if p.incident_text]
        if holders:
            holder = holders[0]
            own = " ".join(e["speech"] for e in participant_lines if e["speaker"] == holder.agent_id)
            clue_voiced = bool(own) and _incident_voiced(holder, own)
        return {
            "delivered": all(v["approve"] is not None for v in votes) and len(votes) == len(participants),
            "all_approve": all(v["approve"] for v in votes),
            "micro_pass_rate": round(micro_pass / micro_total, 4) if micro_total else 0.0,
            "macro_pass": all(not v["violated_constraint"] for v in votes),
            "dynamic_clue_voiced": clue_voiced,
            "voiced_preference_rate": round(voiced / len(participants), 4),
            "participation_entropy": round(_entropy([counts[p.agent_id] for p in participants]), 4),
            "adjacent_repeat_rate": round(sum(1 for s in adjacent if s >= REPEAT_SIMILARITY) / len(adjacent), 4)
            if adjacent else 0.0,
            "moderator_interventions": interventions,
            "participant_turns": dict(counts),
        }


def _constraint_count(participant: Participant) -> int:
    constraints = participant.constraints
    count = 0
    count += 1 if "max_cost" in constraints else 0
    count += 1 if "min_quality" in constraints else 0
    count += len(constraints.get("forbid_tags", []))
    count += 1 if constraints.get("any_tags") else 0
    count += len(participant.personal_forbid)
    return count


def _voiced_own_constraint(participant: Participant, text: str) -> bool:
    constraints = participant.constraints
    if not text:
        return False
    if "max_cost" in constraints and ("预算" in text or "币" in text):
        return True
    if "min_quality" in constraints and ("档" in text or "品质" in text or "体面" in text):
        return True
    if constraints.get("forbid_tags") and any(tag in text for tag in constraints["forbid_tags"]):
        return True
    if constraints.get("any_tags") and any(tag in text for tag in constraints["any_tags"]):
        return True
    return bool(participant.personal_forbid) and any(tag in text for tag in participant.personal_forbid)


def _incident_voiced(participant: Participant, text: str) -> bool:
    """A hazard counts as disclosed only if both the venue and what happened are named."""
    if not participant.incident_text:
        return False
    spot_id = (participant.incident_override or {}).get("target_spot_id", "")
    spot_label = ""
    for spot in _menu()["spots"]:
        if spot["id"] == spot_id:
            spot_label = spot["label"]
    venue_named = bool(spot_id and (spot_id in text or (spot_label and spot_label in text)))
    if not spot_id:  # personal-state incidents name the tag instead of a venue
        venue_named = any(tag in text for tag in participant.personal_forbid) or "烟" in text or "台阶" in text
    what_happened = any(word in text for word in ("潮", "积水", "湿", "加收", "涨", "清理费", "烟熏", "台阶", "漏雨"))
    return venue_named and what_happened
