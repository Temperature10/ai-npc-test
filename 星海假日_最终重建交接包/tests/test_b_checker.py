"""Roundtable scoring depends on the frozen oracle and the submitted ballot."""

import pytest

from eval.checker import score_b
from eval.course_report import summarize_b


def episode():
    expected = {"spot_id": "terrace", "budget_tier": "low", "activity_id": "tea"}
    participants = ["a", "b", "c", "d"]
    return {
        "scenario_id": "example", "condition": "policy", "seed": 42, "subset": "dynamic",
        "participants": participants,
        "votes": [{"agent_id": who, "model_approve": True, "approve": True} for who in participants],
        "feasible_plan": expected,
        "feasible_plans": [["terrace", "low", "tea"], ["terrace", "low", "walk"]],
        "final_plan": dict(expected, delivered=True),
        "metrics": {
            "raw_proposal": expected.copy(), "proposal_valid": True, "proposal_fallback": False,
            "fallback_reason": None, "delivered": True, "macro_pass": True, "all_approve": True,
        },
    }


@pytest.mark.parametrize("change", [{"budget_tier": "high"}, {"activity_id": "swim"}])
def test_unanimous_votes_and_matching_spot_cannot_override_frozen_constraints(change):
    trace = episode()
    trace["final_plan"].update(change)
    trace["metrics"]["raw_proposal"].update(change)
    row = score_b(trace)
    assert row["proposal_valid"] == 1  # A legal public choice can still violate a private rule.
    assert row["delivered"] == 1 and row["chose_expected_plan"] == 0
    assert row["macro_pass"] == row["raw_proposal_feasible"] == row["unassisted_pass"] == 0
    assert row["all_approve"] == 0


def test_different_feasible_plan_passes_without_exact_match_or_unanimity():
    trace = episode()
    trace["final_plan"]["activity_id"] = "walk"
    trace["metrics"]["raw_proposal"]["activity_id"] = "walk"
    trace["metrics"]["macro_pass"] = False
    trace["votes"][0].update(model_approve=False, approve=False)
    row = score_b(trace)
    assert row["chose_expected_plan"] == row["all_approve"] == 0
    assert row["macro_pass"] == row["raw_proposal_feasible"] == row["unassisted_pass"] == 1
    assert summarize_b([row])[0]["fallback_pass_rate"] is None


@pytest.mark.parametrize("raw, reason", [
    (None, "missing_proposal"),
    ({"spot_id": "terrace", "budget_tier": "high", "activity_id": "tea"}, "invalid_proposal"),
])
def test_successful_fallback_does_not_count_as_an_unassisted_success(raw, reason):
    trace = episode()
    trace["metrics"].update(raw_proposal=raw, proposal_valid=False, proposal_fallback=True,
                            fallback_reason=reason)
    row = score_b(trace)
    assert row["macro_pass"] == row["proposal_fallback"] == 1
    assert row["proposal_valid"] == row["raw_proposal_feasible"] == row["unassisted_pass"] == 0
    assert row["fallback_reason"] == reason
    summary = summarize_b([row, score_b(episode())])[0]
    assert summary["proposal_fallback_rate"] == summary["proposal_valid_rate"] == 0.5
    assert summary["raw_proposal_feasible_rate"] == summary["unassisted_pass_rate"] == 0.5
    assert summary["fallback_pass_rate"] == summary["macro_pass_rate_mean"] == 1.0


def test_pending_ballot_is_not_a_delivery_even_if_the_audit_plan_would_be_feasible():
    trace = episode()
    trace["expected_trap_spot"] = "other_site"
    trace["final_plan"]["delivered"] = False
    trace["metrics"].update(proposal_valid=False, proposal_fallback=True,
                            fallback_reason="no_publicly_feasible_plan")
    row = score_b(trace)
    assert row["raw_proposal_feasible"] == 1
    assert row["delivered"] == row["macro_pass"] == row["all_approve"] == row["avoided_trap"] == 0
    assert summarize_b([row])[0]["fallback_pass_rate"] == 0


def test_duplicate_votes_cannot_replace_a_missing_participant():
    trace = episode()
    trace["votes"][0] = trace["votes"][1]
    row = score_b(trace)
    assert row["delivered"] == row["macro_pass"] == row["unassisted_pass"] == 0


def test_legacy_trace_keeps_old_columns_and_does_not_dilute_the_audit():
    trace = episode()
    trace["final_plan"]["budget_tier"] = "high"
    trace["metrics"] = {"delivered": True, "all_approve": True, "macro_pass": True}
    legacy = score_b(trace)
    assert legacy["macro_pass"] == legacy["chose_expected_plan"] == 1
    assert "proposal_fallback" not in legacy
    assert "proposal_fallback_rate" not in summarize_b([legacy])[0]
    mixed = summarize_b([legacy, score_b(episode())])[0]
    assert mixed["n_episodes"] == 2 and mixed["proposal_audit_n"] == 1


def test_new_trace_cannot_use_model_metrics_in_place_of_a_missing_oracle():
    trace = episode()
    del trace["feasible_plans"]
    with pytest.raises(ValueError, match="feasible_plans"):
        score_b(trace)
