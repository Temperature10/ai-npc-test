"""Four-way travel-planning roundtable with three moderator policies (course track C18).

Moderation sees the public transcript and speaker counts. Private evidence only goes to
its holder, and the engine checks the complete state independently at the final vote.
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter
from dataclasses import dataclass, field

from .conditions import Condition
from .llm_client import LLMClient
from .memory_store import MemoryStore
from .prompts import RoundtablePayload
from . import world_data

REPEAT_SIMILARITY = 0.82
MODERATOR_TEMPLATES = [
    "各位，先把目的地、预算和活动三件事分开说清楚帕。",
    "时间过半了，请还没表态的旅客补充一下自己的条件帕。",
]
PUBLIC_MODERATION = (
    "帕姆只能依据公开发言和黑板主持。请大家主动说明对草案的异议、涉及的地点和消息来源，"
    "转述的消息应注明待核实。每人都有复核机会，有公开顾虑的旅客优先。"
)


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
    blackboard_history: dict | None = None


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
    def bigrams(text: str) -> Counter:
        letters = "".join(c for c in text.lower() if c.isalnum())
        return Counter(zip(letters, letters[1:]))
    x, y = bigrams(a), bigrams(b)
    norm = math.sqrt(sum(n*n for n in x.values()) * sum(n*n for n in y.values()))
    return sum(n * y[k] for k, n in x.items()) / norm if norm else 0.0


def _entropy(counts: list[int]) -> float:
    total = sum(counts)
    if total <= 0 or len(counts) <= 1:
        return 0.0
    probs = [c / total for c in counts if c > 0]
    return -sum(p * math.log(p) for p in probs) / math.log(len(counts))


def _affirmed(text: str, terms: tuple[str, ...]) -> bool:
    return any(not re.search(r"(?:没有|并无|不再|不会|并不|毫无|无须|无需|不)[的了\s]*$", text[:match.start()])
               for term in terms for match in re.finditer(re.escape(term), text))


def _aliases(entry: dict, kind: str) -> list[str]:
    """Speakers rarely quote a menu label verbatim ("精致茶歇" for "精致茶歇 · 190 币")."""
    names = [entry["id"], entry["label"], entry["label"].split(" · ")[0].strip()]
    if kind == "budget":
        names.append(f"{entry['cost']} 币")
    return [name for name in names if name]


def _proposals_in(transcript: list[dict]) -> list[tuple[str, str, str]]:
    """Only treat an explicitly proposed, complete menu combination as a proposal."""
    menu = _menu()
    snapshots: list[tuple[str, str, str]] = []
    for entry in transcript:
        text = entry["speech"]
        if entry["speaker"] != "agenda" and not any(w in text for w in ("我提议", "我的方案", "我建议选", "我推荐", "我投")):
            continue
        spot = budget = activity = None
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


PLAN_KEYS = ("spot_id", "budget_tier", "activity_id")


def _plan_ids(plan: tuple[str, str, str]) -> dict:
    return dict(zip(PLAN_KEYS, plan))


def _next_speaker(counts: dict[str, int], transcript: list[dict], draft: dict | None = None) -> str:
    """Choose from public IDs only. Break ties by seating order outside draft review."""
    if draft is None:
        order = sorted(counts, key=counts.get)
        if len(order) > 1 and transcript and transcript[-1]["speaker"] == order[0]:
            return order[1]
        return order[0]

    lines = [entry for entry in transcript if entry["speaker"] in counts]
    latest = {entry["speaker"]: entry["speech"] for entry in lines}
    repeated = None
    if len(lines) >= 2 and _similarity(lines[-1]["speech"], lines[-2]["speech"]) >= REPEAT_SIMILARITY:
        repeated = lines[-1]["speaker"]

    def priority(agent_id: str) -> tuple:
        speech = latest.get(agent_id, "")
        names_venue = draft["spot_id"] in speech or draft["spot_label"] in speech
        objection = _affirmed(speech, ("反对", "顾虑", "担心", "有风险", "需要复核", "不同意"))
        return (-counts[agent_id], agent_id != repeated, objection, names_venue)

    # Insertion order is the public seating order and breaks otherwise identical bids.
    return max(counts, key=priority)


@dataclass
class ConstraintBlackboard:
    max_budget: int | None = None
    min_quality: int | None = None
    required_groups: list[list[str]] = field(default_factory=list)
    forbid_tags: set[str] = field(default_factory=set)
    site_tags: dict[str, set[str]] = field(default_factory=dict)
    surcharges: dict[str, int] = field(default_factory=dict)
    eliminated_spots: dict[str, str] = field(default_factory=dict)
    draft_plan: dict | None = None
    critiques: list[dict] = field(default_factory=list)

    def snapshot(self) -> dict:
        return {
            "draft_plan": self.draft_plan and dict(self.draft_plan),
            "eliminated_spots": dict(self.eliminated_spots),
            "discovered_constraints": {
                "max_budget": self.max_budget, "min_quality": self.min_quality,
                "must_tags": sorted({tag for group in self.required_groups for tag in group}),
                "required_any": [list(group) for group in self.required_groups],
                "forbid_tags": sorted(self.forbid_tags),
            },
            "critiques": list(self.critiques),
        }

    def observe(self, entry: dict, turn: int) -> None:
        """Update public facts from the utterance, never from the speaker's character card."""
        text = entry["speech"]
        for value in re.findall(r"(?:不得超过|不超过|最多|上限|封顶|限额)[为是：:\s]*(\d+)\s*(?:币|元)?", text):
            amount = int(value)
            self.max_budget = amount if self.max_budget is None else min(amount, self.max_budget)
        for value in re.findall(r"(?:至少|最低|不低于)\s*([123])\s*档", text):
            self.min_quality = max(self.min_quality or 0, int(value))
        all_tags = {tag for group in ("spots", "activities") for item in _menu()[group] for tag in item["tags"]}
        for clause in re.split(r"[；;。！!，,]", text):
            tags = set(re.findall(r"[a-z]+(?:_[a-z]+)*", clause)) & all_tags
            if any(word in clause for word in ("绝不", "禁忌", "忌讳", "不能碰", "避开", "不要", "不能去")):
                self.forbid_tags.update(tags)
            for phrase, tag in (("潮湿", "humid"), ("泥泞", "muddy"), ("赶行程", "rushed"),
                                ("走马观花", "rushed"), ("烟熏", "smoky")):
                if re.search(r"(?:我怕|我忌|我不接受|我不能接受|我讨厌|绝不去|尽量避开|忌讳).{0,5}" + phrase, clause):
                    self.forbid_tags.add(tag)
            if tags and any(word in clause for word in ("必须有", "需要包含", "至少包含")):
                group = sorted(tags)
                if group not in self.required_groups:
                    self.required_groups.append(group)
        for sentence in re.split(r"[。！!；;]", text):
            named = [s["id"] for s in _menu()["spots"] if s["id"] in sentence or s["label"] in sentence]
            # Do not attach a hazard to both locations in an ambiguous comparison.
            if len(named) == 1:
                spot = named[0]
                if _affirmed(sentence, ("返潮", "积水", "湿滑", "潮湿", "漏雨", "打湿")):
                    self.site_tags.setdefault(spot, set()).add("humid")
                if _affirmed(sentence, ("加收", "加费", "另收", "附加费", "清理费")):
                    charge = re.search(r"(?:加收|加费|另收|附加费|清理费)[为是：:\s]*(\d+)\s*(?:币|元)", sentence)
                    if charge:
                        self.surcharges[spot] = int(charge[1])
            if re.search(r"(?:忌|怕|不能|受不了|避开).{0,3}(?:烟熏|烟味)", sentence):
                self.forbid_tags.add("smoky")
            if "台阶" in sentence and any(word in sentence for word in ("爬不", "去不了", "旧伤")):
                self.forbid_tags.add("hilltop_steps")

        if self.draft_plan and 6 <= turn <= 10:
            draft = tuple(self.draft_plan[k] for k in PLAN_KEYS)
            details = self.public_details(draft)
            named = details["spot_id"] in text or details["spot_label"] in text
            if named and not self.accepts(draft) and any(word in text for word in
                    ("反对", "复核", "不适合", "去不了", "加收", "潮湿", "湿滑", "积水", "否决", "超预算", "不能")):
                self.critiques.append({"turn": turn, "speaker": entry["speaker"],
                                       "spot_id": draft[0], "speech": text})
                if not any(self.accepts(p) for p in enumerate_plans() if p[0] == draft[0]):
                    self.eliminated_spots.setdefault(draft[0], entry["name"] + "：" + text)

    def public_details(self, plan: tuple[str, str, str]) -> dict:
        return plan_details(plan, {"target_spot_id": plan[0], "add_tags": self.site_tags.get(plan[0], set()),
                                   "surcharge": self.surcharges.get(plan[0], 0)})

    def accepts(self, plan: tuple[str, str, str]) -> bool:
        details = self.public_details(plan)
        tags = set(details["tags"])
        return (plan[0] not in self.eliminated_spots
                and (self.max_budget is None or details["per_person_cost"] <= self.max_budget)
                and (self.min_quality is None or details["quality"] >= self.min_quality)
                and not self.forbid_tags.intersection(tags)
                and all(tags.intersection(group) for group in self.required_groups))

    def candidates(self, preferred: list[tuple[str, str, str]]) -> list[tuple[str, str, str]]:
        ordered = dict.fromkeys([*preferred, *enumerate_plans()])
        return [plan for plan in ordered if self.accepts(plan)]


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
        residents = {p.agent_id: p for p in participants}
        counts = dict.fromkeys(residents, 0)
        interventions = 0
        moderator_id = "pompom"
        moderator_card = cards[moderator_id]

        if not participants or len(residents) != len(participants):
            raise ValueError("圆桌参与者必须非空且不能重复")
        if moderator_mode not in {"none", "rule", "policy"}:
            raise ValueError("未知圆桌模式")
        if not all(_menu().get(section) for section in ("spots", "budgets", "activities")):
            raise ValueError("圆桌菜单缺少可表决的地点、预算或活动")
        max_turns = min(10, max(1, max_turns))
        board = ConstraintBlackboard() if moderator_mode == "policy" else None
        snapshots = []
        if player_suggestion:
            self._append(transcript, turns, "player", "联络官", player_suggestion, 0, "player")
            if board:
                board.observe(transcript[-1], 0)
        if initial_proposal:
            details = plan_details(initial_proposal)
            line = (f"议题起始选项：{details['spot_label']} + {details['budget_label']} + "
                    f"{details['activity_label']}，人均 {details['per_person_cost']} 币。")
            self._append(transcript, turns, "agenda", "议题", line, 0, "agenda")

        initial = [initial_proposal] if initial_proposal else []
        for turn in range(1, max_turns + 1):
            if board and turn == 5:
                candidates = board.candidates(initial)
                draft = (candidates or initial or enumerate_plans())[0]
                board.draft_plan = _plan_ids(draft)
                details = board.public_details(draft)
                line = f"初稿：{details['spot_label']}、{details['budget_label']}、{details['activity_label']}。"
                payload = self._moderator_payload(moderator_card, topic, turn, max_turns, transcript,
                                                  PUBLIC_MODERATION)
                payload.public_board = json.dumps(board.snapshot(), ensure_ascii=False)
                intent, _ = self.client.complete(payload, kind="roundtable_moderator")
                self._append(transcript, turns, moderator_id, moderator_card["name"], line + intent.speech, turn, "moderator")
                interventions += 1
            elif (moderator_mode == "rule" and turn in (4, 8)) or (board and turn == 9):
                if board:
                    draft = tuple(board.draft_plan[k] for k in PLAN_KEYS)
                    feasible = board.candidates([draft])
                    if feasible:
                        revised = board.public_details(feasible[0])
                        line = (f"修正讨论：按已公开约束保留{revised['spot_label']}、"
                                f"{revised['budget_label']}、{revised['activity_label']}。请最后核对帕。")
                    else:
                        line = "当前没有同时满足黑板约束的选项，请明确未解决的分歧帕。"
                else:
                    line = MODERATOR_TEMPLATES[0 if turn == 4 else 1]
                payload = self._moderator_payload(moderator_card, topic, turn, max_turns, transcript, line)
                if board:
                    payload.public_board = json.dumps(board.snapshot(), ensure_ascii=False)
                intent, _ = self.client.complete(payload, kind="roundtable_moderator")
                self._append(transcript, turns, moderator_id, moderator_card["name"], intent.speech, turn, "moderator")
                interventions += 1
            else:
                directive = ""
                critique = None
                if board and board.draft_plan and 6 <= turn <= 8:
                    draft = tuple(board.draft_plan[k] for k in PLAN_KEYS)
                    critique = board.public_details(draft)
                    speaker = residents[_next_speaker(counts, transcript, critique)]
                    directive = f"{speaker.name}，请核对草案，具体说明影响方案的约束或场地变化。"
                    # Only the selected participant gets to evaluate the draft with private facts.
                    critique["self_violations"] = violations(
                        plan_details(draft, speaker.incident_override) if speaker.incident_override else critique,
                        speaker.constraints, speaker.personal_forbid)
                else:
                    speaker = residents[_next_speaker(counts, transcript)]
                payload = self._participant_payload(speaker, topic, turn, max_turns, transcript, directive)
                if board:
                    payload.public_board = json.dumps(board.snapshot(), ensure_ascii=False)
                    payload.critique_plan = critique
                intent, _ = self.client.complete(payload, kind="roundtable_turn")
                self._append(transcript, turns, speaker.agent_id, speaker.name, intent.speech, turn, "participant")
                counts[speaker.agent_id] += 1
                if board:
                    board.observe(transcript[-1], turn)
            if board:
                snapshots.append({"turn": turn, **board.snapshot()})

        return self._finalize(topic_id, topic, participants, moderator_mode, max_turns, truth_incident,
                              initial, transcript, turns, counts, board, snapshots, interventions)

    def _finalize(self, topic_id, topic, participants, moderator_mode, max_turns, truth_incident,
                  initial, transcript, turns, counts, board, snapshots, interventions, *, fixed_pool=False):
        cards = world_data.characters()
        moderator_card = cards["pompom"]
        # All modes submit exactly one enum-limited final proposal. Only policy participants
        # were shown the evolving board / draft; baselines have the public transcript alone.
        public = board or ConstraintBlackboard()
        if board is None:
            for entry in transcript:
                if entry["speaker"] in counts or entry["speaker"] == "player":
                    public.observe(entry, 0)
        discussed = list(reversed(_proposals_in(transcript)))
        review_plan = initial
        if fixed_pool:
            # Harbor comparison: identical ordered menu and proposer for every treatment.
            options = list(dict.fromkeys([*initial, *enumerate_plans()]))
        elif board:
            if board.draft_plan:
                review_plan = [tuple(board.draft_plan[k] for k in PLAN_KEYS)]
            options = board.candidates([*review_plan, *discussed])
        else:
            # A baseline can propose anything on the menu. Order by what was said;
            # giving it the solver's preferred feasible plan would expose the intervention.
            options = list(dict.fromkeys([*discussed, *initial, *enumerate_plans()]))
        proposer = participants[0] if fixed_pool or moderator_mode == "none" else None
        card = cards[proposer.agent_id] if proposer else moderator_card
        proposal = (self._participant_payload(proposer, topic, max_turns + 1, max_turns, transcript, "")
                    if proposer else self._moderator_payload(card, topic, max_turns + 1, max_turns, transcript, ""))
        # Preserve the proposal and four vote slots even when the public demands conflict.
        # The audit ballot is a legal menu combination, but it cannot settle the quest.
        ballot = options or review_plan or enumerate_plans()[:1]
        if not options:
            proposal.moderator_directive = "公开约束无解。保留原案供表决记录，说明尚待协商。"
        proposal.feasible_plans = [_plan_ids(option) for option in ballot]
        proposal.menu_text = menu_text()
        proposal.public_board = json.dumps(board.snapshot(), ensure_ascii=False) if board else ""
        intent, proposal_usage = self.client.complete(proposal, kind="roundtable_final")
        raw = intent.proposed_plan
        suggested = tuple((raw or {}).get(k) for k in PLAN_KEYS)
        fallback_reason = None
        if not options:
            fallback_reason = "no_publicly_feasible_plan"
        elif raw is None:
            fallback_reason = "missing_proposal"
        elif suggested not in options:
            fallback_reason = "invalid_proposal"
        plan = ballot[0] if fallback_reason else suggested
        details_public = public.public_details(plan)
        details_truth = plan_details(plan, truth_incident)
        plan_label = " + ".join(details_public[key] for key in ("spot_label", "budget_label", "activity_label"))
        title = "终案" if options else "公开约束无解，暂存待议方案"
        self._append(transcript, turns, proposal.agent_id, card["name"], f"{title}：{plan_label}。", max_turns+1, "proposal")
        hazard_spots = set(public.site_tags) | set(public.surcharges)
        votes = []
        for participant in participants:
            knows_incident = bool(participant.incident_text) or (details_truth["spot_id"] in hazard_spots)
            seen_details = (plan_details(plan, participant.incident_override)
                            if participant.incident_override else details_public)
            self_violations = violations(seen_details, participant.constraints, participant.personal_forbid)
            payload = self._vote_payload(participant, topic, max_turns, transcript, seen_details, self_violations)
            intent, vote_usage = self.client.complete(payload, kind="roundtable_vote")
            model_approve = intent.vote if intent.vote is not None else _reads_as_approval(intent.speech)
            if fixed_pool:
                model_approve = intent.vote is True and not vote_usage["degraded"]
            engine_violations = violations(details_truth, participant.constraints, participant.personal_forbid)
            votes.append({
                "agent_id": participant.agent_id,
                "name": participant.name,
                "model_approve": model_approve,
                **({"raw_vote": intent.vote, "degraded": bool(vote_usage["degraded"])} if fixed_pool else {}),
                "approve": bool(options) and model_approve and not engine_violations,
                "violated_constraint": "；".join(engine_violations),
                "knew_incident": knows_incident,
                "reason": intent.speech,
            })
            turns.append({"turn": max_turns + 2, "speaker": participant.agent_id,
                          "role_type": "vote", "speech": intent.speech})

        metrics = self._metrics(participants, transcript, counts, votes, details_truth, interventions)
        metrics.update({
            "raw_proposal": raw,
            **({"proposal_degraded": bool(proposal_usage["degraded"])} if fixed_pool else {}),
            "candidate_count": len(options),
            "proposal_valid": fallback_reason is None,
            "proposal_fallback": fallback_reason is not None,
            "fallback_reason": fallback_reason,
            "delivered": bool(options) and metrics["delivered"],
        })
        final_plan = dict(details_truth, delivered=metrics["delivered"])
        metrics["dissent_rate"] = sum(not v["model_approve"] for v in votes) / len(votes)
        history = {**board.snapshot(), "snapshots": snapshots,
                   "publicly_feasible": bool(board.candidates([])) if fixed_pool else bool(options)} if board else None
        return RoundtableResult(topic_id, moderator_mode, turns, final_plan, votes, metrics, history)

    # -- helpers -----------------------------------------------------------
    def _append(self, transcript, turns, speaker_id, name, speech, turn_index, role_type) -> None:
        transcript.append({"speaker": speaker_id, "name": name, "speech": speech})
        turns.append({"turn": turn_index, "speaker": speaker_id, "role_type": role_type, "speech": speech})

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
