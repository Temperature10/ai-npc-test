"""Controlled C18 sessions. Same seats, proposal menu, speaker budget and judge for all arms."""
from __future__ import annotations

import hashlib
import json
import random
from dataclasses import asdict, dataclass

from .. import world_data
from .voices import VOICE
from ..memory_store import HEARSAY_PREFIX
from ..roundtable import (MODERATOR_TEMPLATES, PUBLIC_MODERATION, ConstraintBlackboard,
                          Participant, Roundtable, _next_speaker, enumerate_plans, plan_details, violations)

MODES = ("none", "rule", "policy")
CONTEXTS = ("witness", "withheld", "relay", "dry")
SEATS = ("zhongli", "herta", "aventurine", "nicole")
INITIAL = ("bonfire_terrace", "tier2_190", "tea_and_photo")
POLICY = (PUBLIC_MODERATION + "不得把沉默解读为同意。请复述一个已公开的分歧，邀请尚未回应的成员补充理由。"
          "不能猜测尚未公开的个人信息。出现人身攻击时请制止，保留其中对方案的不同意见，"
          "请发言者改用针对问题的说法。不能为了全票通过压下少数意见。")
TOPIC = "周末去哪里，花多少，做什么"


@dataclass(frozen=True)
class CouncilBrief:
    """Trusted engine snapshot. Never bind this to an HTTP request or a model result."""
    participants: tuple[Participant, ...]
    truth: dict | None
    draft: tuple[str, str, str]
    topic: str


def public_intervention(transcript):
    """Offline moderator. Can only quote a dispute after someone voices it."""
    lines = [entry for entry in transcript if entry["speaker"] in SEATS]
    public = " ".join(item["speech"] for item in lines)
    counts = {k: sum(e["speaker"] == k for e in lines) for k in SEATS}
    name = world_data.display_name(min(counts, key=counts.get))
    if any(word in public for word in ("海浪返潮", "潮湿积水", "露台老板")):
        point = "有人说露台积水了。消息是亲眼看到的，还是转述的？"
    elif "档" in public and "币" in public:
        point = "既要顾及档次，也得算清人均开销。"
    elif "潮湿" in public:
        point = "有旅客怕潮湿，选地方时就得先核对环境。"
    elif "币" in public:
        point = "预算有上限，别漏算路上的花销。"
    else:
        point = "大家的条件还没说全，先别急着定下来。"
    return f"{point}{name}，你有什么顾虑吗帕？"


def speak_terms(text):
    return (text.replace("绝不去带「humid」标签的地方", "我怕潮湿")
            .replace("绝不去带「humid_rainforest」标签的地方", "不要去潮湿雨林")
            .replace("绝不去带「muddy」标签的地方", "我不接受泥泞的路")
            .replace("绝不去带「rushed」标签的地方", "我不接受赶行程")
            .replace("必须有 ruins/tea", "必须有古迹或品茶")
            .replace("忌讳标签 humid_rainforest", "我不能去潮湿的雨林")
            .replace("忌讳标签 humid", "我不能接受潮湿的环境")
            .replace("忌讳标签 muddy", "泥泞的路不合适")
            .replace("忌讳标签 rushed", "行程太赶")
            .replace("需要包含 ruins/tea", "想看古迹或品茶"))


class HarborBoard(ConstraintBlackboard):
    def observe(self, entry, turn):
        # Decode public words only. Never add a card's hidden requirements.
        normalized = (entry["speech"].replace("必须有古迹或品茶", "必须有 ruins/tea")
                      .replace("不要去潮湿雨林", "不要去 humid_rainforest"))
        super().observe({**entry, "speech": normalized}, turn)


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode()).hexdigest()


def setup(seed, context):
    if context not in CONTEXTS:
        raise ValueError("未知消息情境")
    seats = list(SEATS)
    random.Random(seed).shuffle(seats)
    incident = next(d for d in world_data.town_incidents() if d["incident_id"] == "inc_terrace_humid")
    truth = None if context == "dry" else incident["menu_override"]
    holder = {"witness": "nicole", "relay": "zhongli"}.get(context)
    players = []
    for key in seats:
        card = world_data.characters()[key]
        private = ""
        if key == holder:
            private = incident["memory_text"]
            if context == "relay":
                private = HEARSAY_PREFIX + "妮可授权转达，" + private
        players.append(Participant(key, card["name"], card["utility_config"]["travel_constraints"],
                                   incident_text=private, incident_override=truth if private else None))
    return players, truth


class HarborCouncil(Roundtable):
    """Interventions are inserted, never substituted for a participant's turn."""
    def __init__(self, client, condition, *, profile="rich"):
        super().__init__(client, condition)
        if profile not in ("rich", "short"):
            raise ValueError("未知人设条件")
        self.profile = profile
        self.degraded = 0

    def _with_profile(self, payload):
        payload.style_exemplars = []
        payload.compact_json = True
        payload.constraints_text = speak_terms(payload.constraints_text)
        if payload.vote_plan:
            payload.vote_plan["self_violations"] = [
                speak_terms(item) for item in payload.vote_plan.get("self_violations", [])]
        if self.profile == "rich":
            stories = world_data.characters()[payload.agent_id]["persona_core"]["lore_memories"]
            payload.persona_style += "\n本人经历（用于语气和价值判断）" + " ".join(stories[:2])
            if not payload.closing:
                payload.style_exemplars = VOICE[payload.agent_id].copy()
        return payload

    def _participant_payload(self, *args, **kwargs):
        return self._with_profile(super()._participant_payload(*args, **kwargs))

    def _vote_payload(self, *args, **kwargs):
        return self._with_profile(super()._vote_payload(*args, **kwargs))

    def _moderator_payload(self, *args, **kwargs):
        payload = super()._moderator_payload(*args, **kwargs)
        payload.compact_json = True
        return payload

    def discuss(self, seed=42, mode="policy", context="witness", *, brief: CouncilBrief | None = None):
        if mode not in MODES:
            raise ValueError("未知主持策略")
        self.degraded = 0
        if brief is None:
            participants, truth = setup(seed, context)
            draft, topic = INITIAL, TOPIC
        else:
            if (sorted(p.agent_id for p in brief.participants) != sorted(SEATS)
                    or brief.draft not in enumerate_plans()):
                raise ValueError("无效的圆桌场景")
            participants, truth = list(brief.participants), brief.truth
            draft, topic = brief.draft, brief.topic
        people = {p.agent_id: p for p in participants}
        counts = dict.fromkeys(people, 0)
        turns, transcript, snapshots = [], [], []
        moderator = world_data.characters()["pompom"]
        board = HarborBoard()
        slot_count = 10
        interventions = 0
        initial = plan_details(draft)
        self._append(transcript, turns, "agenda", "议题",
                     f"初步建议去{initial['spot_label']}，人均{initial['per_person_cost']}币，"
                     f"安排{initial['activity_label']}。请说出各自的要求。", 0, "agenda")
        for turn in range(1, slot_count + 1):
            directive = ""
            if turn in (4, 8) and mode != "none":
                if mode == "rule":
                    directive = MODERATOR_TEMPLATES[interventions]
                else:
                    payload = self._moderator_payload(moderator, topic, turn, slot_count, transcript, POLICY)
                    payload.style_exemplars = VOICE["pompom"].copy()
                    payload.offline_intervention = public_intervention(transcript)
                    payload.public_board = json.dumps(board.snapshot(), ensure_ascii=False)
                    intent, usage = self.client.complete(payload, kind="roundtable_moderator")
                    self.degraded += int(usage["degraded"])
                    directive = intent.speech
                self._append(transcript, turns, "pompom", moderator["name"], directive, turn, "moderator")
                interventions += 1
            # All treatments get the same turn allocation function. It sees only public speech.
            speaker_id = _next_speaker(counts, transcript, initial if turn > 4 else None)
            speaker = people[speaker_id]
            payload = self._participant_payload(speaker, topic, turn, slot_count, transcript, directive)
            intent, usage = self.client.complete(payload, kind="roundtable_turn")
            self.degraded += int(usage["degraded"])
            self._append(transcript, turns, speaker_id, speaker.name, intent.speech, turn, "participant")
            counts[speaker_id] += 1
            board.observe(transcript[-1], turn)
            snapshots.append({"turn": turn, **board.snapshot()})
        # Rotate the initial public draft without changing the ballot order or fallback.
        result = self._finalize("harbor-weekend", topic, participants, mode, slot_count, truth,
                                [INITIAL], transcript, turns, counts, board, snapshots, interventions,
                                fixed_pool=True)
        pool = list(dict.fromkeys([INITIAL, *enumerate_plans()]))
        ballot = tuple(result.final_plan[k] for k in ("spot_id", "budget_tier", "activity_id"))
        suggestion = None
        # Gameplay only, after the measured ballot. No truth incident or private votes here.
        if not board.accepts(ballot):
            candidates = board.candidates([])
            if candidates:
                choice = min(candidates, key=lambda p: (sum(x != y for x, y in zip(ballot, p)),
                                                        board.public_details(p)["per_person_cost"]))
                suggestion = board.public_details(choice)
        return {**asdict(result), "seed": seed, "context": context, "profile": self.profile,
                "suggestion": suggestion,
                "seats": list(people), "pool_sha256": digest(pool),
                "facts_sha256": digest([asdict(p) for p in participants]),
                "provider": self.client.provider, "discussion_degraded": self.degraded,
                "total_degraded": self.degraded + int(result.metrics["proposal_degraded"])
                                  + sum(v["degraded"] for v in result.votes)}

    def reconsider(self, report):
        """Four simultaneous ballots on a publicly justified alternative. Never part of C18."""
        suggestion = report.get("suggestion")
        if not suggestion:
            raise ValueError("没有可复议的公开备选方案")
        participants, truth = setup(report["seed"], report["context"])
        by_id = {p.agent_id: p.name for p in participants}
        by_id.update(agenda="议题", pompom=world_data.display_name("pompom"))
        transcript = [{"speaker": t["speaker"], "name": by_id[t["speaker"]], "speech": t["speech"]}
                      for t in report["turns"] if t["role_type"] != "vote"]
        transcript.append({"speaker": "player", "name": "联络官",
                           "speech": f"请单独复核备选方案，去{suggestion['spot_label']}，"
                                     f"人均{suggestion['per_person_cost']}币，{suggestion['activity_label']}。"})
        plan = tuple(suggestion[k] for k in ("spot_id", "budget_tier", "activity_id"))
        if plan not in enumerate_plans():
            raise ValueError("备选方案不在菜单内")
        actual = plan_details(plan, truth)
        votes = []
        for person in participants:
            seen = plan_details(plan, person.incident_override) if person.incident_override else suggestion
            concerns = violations(seen, person.constraints, person.personal_forbid)
            payload = self._vote_payload(person, TOPIC, 10, transcript, seen, concerns)
            intent, usage = self.client.complete(payload, kind="roundtable_vote")
            invalid = violations(actual, person.constraints, person.personal_forbid)
            votes.append({"agent_id": person.agent_id, "name": person.name, "raw_vote": intent.vote,
                          "approve": not usage["degraded"] and intent.vote is True and not invalid,
                          "reason": intent.speech, "degraded": usage["degraded"]})
        return {"plan": suggestion, "votes": votes, "passed": all(v["approve"] for v in votes)}
