"""L20 and the C18 question: does one participant's private knowledge change the group's choice?"""
import json

import pytest

from backend import world_data
from backend.conditions import get_condition
from backend.intents import Intent
from backend.llm_client import LLMClient
from backend.roundtable import Participant, Roundtable, plan_details, violations


def build(case_id: str):
    case = next(c for c in world_data.benchmark("exp_b_roundtable")["cases"] if c["id"] == case_id)
    incident = case.get("dynamic_incident")
    personal = case.get("personal_update")
    participants = []
    for agent_id in case["participants"]:
        card = world_data.characters()[agent_id]
        text, override, forbid = "", None, []
        if incident and agent_id in incident["witness_agents"]:
            text, override = incident["memory_text"], incident["menu_override"]
        if personal and personal["agent"] == agent_id:
            text, forbid = personal["memory_text"], list(personal["add_forbid_tags"])
        participants.append(Participant(agent_id=agent_id, name=card["name"],
                                        constraints=card["utility_config"].get("travel_constraints", {}),
                                        incident_text=text, incident_override=override,
                                        personal_forbid=forbid))
    return case, participants, (incident["menu_override"] if incident else None)


def run(case_id: str, mode: str, client=None):
    case, participants, truth = build(case_id)
    engine = Roundtable(client or LLMClient(), get_condition("Ours"))
    initial = case["initial_proposal"]
    return case, engine.run(
        topic_id=case["id"], topic=case["topic"], participants=participants, moderator_mode=mode,
        max_turns=case.get("max_discussion_turns", 10),
        player_suggestion=case.get("player_suggestion", ""),
        initial_proposal=(initial["spot_id"], initial["budget_tier"], initial["activity_id"]),
        truth_incident=truth)


def test_only_this_speakers_lines_are_assistant_turns():
    """L05: everyone else must arrive as a prefixed user turn or the voices blur together."""
    _, participants, _ = build("B01")
    engine = Roundtable(LLMClient(), get_condition("Ours"))
    transcript = [
        {"speaker": "zhongli", "name": "钟离", "speech": "我偏好品茶。"},
        {"speaker": "herta", "name": "大黑塔", "speech": "别选潮湿的地方。"},
    ]
    payload = engine._participant_payload(participants[0], "周末一日游", 3, 10, transcript, "")
    messages = payload.render_messages()
    assistants = [m for m in messages if m["role"] == "assistant"]
    assert len(assistants) == 1 and assistants[0]["content"] == "我偏好品茶。"
    assert any(m["content"].startswith("[大黑塔发言]: ") for m in messages)


def test_static_case_converges_to_a_plan_everyone_can_accept():
    case, result = run("B01", "policy")
    assert result.metrics["macro_pass"] is True
    assert all(vote["approve"] for vote in result.votes)
    assert len(result.votes) == len(case["participants"])
    assert result.metrics["proposal_valid"] and not result.metrics["proposal_fallback"]
    assert result.metrics["fallback_reason"] is None
    assert result.metrics["raw_proposal"] == {
        key: result.final_plan[key] for key in ("spot_id", "budget_tier", "activity_id")}


def test_baseline_final_proposer_never_uses_blackboard_pruning(monkeypatch):
    from backend.roundtable import ConstraintBlackboard

    def unexpected_pruning(*args):
        raise AssertionError("constraint pruning is a policy-only intervention")

    monkeypatch.setattr(ConstraintBlackboard, "candidates", unexpected_pruning)
    for mode in ("none", "rule"):
        _, result = run("B05", mode)
        assert result.blackboard_history is None
        assert len(result.votes) == 4


def test_policy_moderator_gets_the_quiet_witness_to_speak_up():
    """B05: only Zhongli saw the terrace flood, and he is a reserved character."""
    _, silent = run("B05", "none")
    _, directed = run("B05", "policy")
    assert directed.metrics["dynamic_clue_voiced"] is True
    assert directed.final_plan["spot_id"] != "bonfire_terrace"
    assert directed.metrics["macro_pass"] is True
    assert silent.metrics["dynamic_clue_voiced"] is False
    assert silent.final_plan["spot_id"] == "bonfire_terrace"


def test_the_group_follows_the_hazard_when_the_venues_are_swapped():
    """B05/B06 are the same room with the hazard on the other venue; the choice must flip."""
    _, first = run("B05", "policy")
    _, second = run("B06", "policy")
    assert first.final_plan["spot_id"] != second.final_plan["spot_id"]


def test_engine_overrules_a_model_vote_that_breaks_a_hard_constraint():
    _, result = run("B05", "none")
    herta = next(vote for vote in result.votes if vote["agent_id"] == "herta")
    assert herta["model_approve"] is True       # she was never told the terrace is wet
    assert herta["approve"] is False            # the engine still checks the真 constraint
    assert "humid" in herta["violated_constraint"]


def test_surcharge_disclosure_keeps_the_budget_holder_whole():
    _, result = run("B07", "policy")
    assert result.metrics["dynamic_clue_voiced"] is True
    assert result.final_plan["per_person_cost"] <= 200
    assert result.metrics["macro_pass"] is True


def test_constraint_checker_is_independent_of_the_conversation():
    details = plan_details(("bonfire_terrace", "tier2_190", "tea_and_photo"),
                           {"target_spot_id": "bonfire_terrace", "add_tags": ["humid"]})
    herta = world_data.characters()["herta"]["utility_config"]["travel_constraints"]
    nicole = world_data.characters()["nicole"]["utility_config"]["travel_constraints"]
    assert violations(details, herta)
    assert not violations(details, nicole)


def test_every_participant_has_a_vote_recorded_both_ways():
    _, result = run("B09", "rule")
    for vote in result.votes:
        assert set(vote) >= {"model_approve", "approve", "violated_constraint", "knew_incident"}

def test_matched_budget_and_public_only_draft_repair():
    for mode in ("none", "rule", "policy"):
        client = LLMClient()
        _, result = run("B05", mode, client)
        assert client.ledger.summary()["total_calls"] == 15
        if mode != "policy":
            assert result.blackboard_history is None
            continue
        board = result.blackboard_history
        assert len(board["snapshots"]) == 10
        assert board["snapshots"][3]["draft_plan"] is None
        assert board["snapshots"][4]["draft_plan"]["spot_id"] == "bonfire_terrace"
        assert board["snapshots"][4]["eliminated_spots"] == {}
        first = board["critiques"][0]
        assert (first["turn"], first["speaker"], first["spot_id"]) == (6, "zhongli", "bonfire_terrace")
        assert "海滨篝火露台" in board["eliminated_spots"]["bonfire_terrace"]
        assert result.final_plan["spot_id"] not in board["eliminated_spots"]
        assert board["discovered_constraints"]["min_quality"] == 2
        assert board["discovered_constraints"]["max_budget"] == 200


def test_structured_vote_is_binding_even_with_contradictory_prose():
    from backend.intents import parse_intent
    class Contrarian(LLMClient):
        def complete(self, payload, *, kind="chat"):
            intent, usage = super().complete(payload, kind=kind)
            if kind == "roundtable_vote":
                intent = parse_intent({"speech": "赞成", "approve": False})
            return intent, usage

    _, result = run("B01", "policy", Contrarian())
    assert result.metrics["macro_pass"]
    assert result.metrics["dissent_rate"] == 1
    assert not any(vote["approve"] for vote in result.votes)


def test_silent_witness_keeps_private_facts_off_board_and_governs_engine_recheck():
    class Silent(LLMClient):
        def complete(self, payload, *, kind="chat"):
            intent, usage = super().complete(payload, kind=kind)
            if kind == "roundtable_turn" and payload.private_incident:
                return Intent(speech="我没有新的公开信息。"), usage
            return intent, usage
    _, result = run("B05", "policy", Silent())
    assert not result.blackboard_history["eliminated_spots"]
    assert not result.blackboard_history["critiques"]
    assert result.final_plan["spot_id"] == "bonfire_terrace"
    assert any(v["model_approve"] and not v["approve"] for v in result.votes)

def test_negated_hazard_and_named_surcharge_stay_bound_to_the_public_utterance():
    from backend.roundtable import ConstraintBlackboard
    board = ConstraintBlackboard()
    board.observe({"name": "妮可", "speaker": "nicole",
                   "speech": "海滨篝火露台没有积水。古迹观星茶亭原价120币，今日加收35币。"}, 2)
    assert not board.site_tags
    assert board.surcharges == {"ruins_tea_pavilion": 35}


def test_changing_private_knowledge_cannot_change_public_scheduling_or_candidates():
    """Keep the public messages identical while changing who privately objects."""
    class QuietRoom(LLMClient):
        def __init__(self):
            super().__init__()
            self.moderation = []

        def complete(self, payload, *, kind="chat"):
            intent, usage = super().complete(payload, kind=kind)
            if kind == "roundtable_turn":
                return Intent(speech=f"{payload.agent_name}暂时没有补充。"), usage
            if kind in ("roundtable_moderator", "roundtable_final"):
                self.moderation.append(payload.render_messages())
            return intent, usage

    def meet(holder):
        _, participants, incident = build("B05")
        for user in participants:
            user.incident_text = "仅本人知道的消息" if user.agent_id == holder else ""
            user.incident_override = incident if user.agent_id == holder else None
            user.constraints = {"max_cost": 1} if user.agent_id == holder else {}
            user.personal_forbid = ["smoky"] if user.agent_id == holder else []
        client = QuietRoom()
        result = Roundtable(client, get_condition("Ours")).run(
            topic_id="public-test", topic="周末出游", participants=participants,
            moderator_mode="policy", initial_proposal=("bonfire_terrace", "tier2_190", "tea_and_photo"),
            truth_incident=incident)
        assert len(client.moderation) == 3
        assert "仅本人知道的消息" not in json.dumps(client.moderation, ensure_ascii=False)
        assert [vote["agent_id"] for vote in result.votes if vote["violated_constraint"]] == [holder]
        return ([row for row in result.turns if row["role_type"] != "vote"], client.moderation,
                result.blackboard_history, result.metrics["raw_proposal"])

    assert meet("zhongli") == meet("nicole")


def test_public_objection_changes_review_order_without_monopolising_the_floor():
    class PublicConcern(LLMClient):
        def complete(self, payload, *, kind="chat"):
            intent, usage = super().complete(payload, kind=kind)
            if kind == "roundtable_turn" and payload.agent_id == "nicole":
                intent.speech = "海滨篝火露台这个选项让我有顾虑。"
            return intent, usage

    _, result = run("B01", "policy", PublicConcern())
    speakers = [row["speaker"] for row in result.turns if 6 <= row["turn"] <= 8]
    assert speakers[0] == "nicole" and len(set(speakers)) == 3
    assert set(result.metrics["participant_turns"].values()) == {2}


@pytest.mark.parametrize("mode", ["none", "rule", "policy"])
@pytest.mark.parametrize(("raw", "reason"), [
    (None, "missing_proposal"),
    ({"spot_id": "imaginary", "budget_tier": "tier2_190", "activity_id": "tea_and_photo"}, "invalid_proposal"),
])
def test_fallback_preserves_model_submission_and_budget(mode, raw, reason):
    class InvalidProposal(LLMClient):
        def complete(self, payload, *, kind="chat"):
            intent, usage = super().complete(payload, kind=kind)
            if kind == "roundtable_final":
                self.ballot = payload.feasible_plans
                intent.proposed_plan = raw
            return intent, usage

    client = InvalidProposal()
    _, result = run("B01", mode, client)
    metrics = json.loads(json.dumps(result.metrics))
    assert metrics["raw_proposal"] == raw and metrics["fallback_reason"] == reason
    assert metrics["proposal_fallback"] and not metrics["proposal_valid"]
    assert metrics["candidate_count"] == len(client.ballot)
    assert all(result.final_plan[key] == value for key, value in client.ballot[0].items())
    assert client.ledger.summary()["total_calls"] == 15


def test_no_publicly_feasible_candidate_retains_ballots_but_cannot_settle():
    _, participants, _ = build("B01")
    client = LLMClient()
    result = Roundtable(client, get_condition("Ours")).run(
        topic_id="budget-test", topic="周末出游", participants=participants, moderator_mode="policy",
        initial_proposal=("bonfire_terrace", "tier2_190", "tea_and_photo"), player_suggestion="预算上限 1 币。")
    assert result.metrics["candidate_count"] == 0
    assert result.metrics["fallback_reason"] == "no_publicly_feasible_plan"
    assert not result.blackboard_history["publicly_feasible"]
    assert not result.final_plan["delivered"] and not result.metrics["all_approve"]
    assert len(result.votes) == 4 and all(vote["model_approve"] for vote in result.votes)
    assert not any(vote["approve"] for vote in result.votes)
    assert client.ledger.summary()["total_calls"] == 15
