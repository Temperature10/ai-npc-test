"""The willingness gate: pure, anti-sycophantic, and immune to empty-handed claims (L06, L14)."""
import copy

import pytest

from backend.decision_policy import evaluate_request


def ctx(**overrides) -> dict:
    base = {
        "actor": "herta", "is_request": True, "affinity": 50.0, "request_cost": 65.0,
        "matched_desire_score": 0.0, "verified_physical_items": [], "claimed_items": [],
        "triggered_hard_veto": False, "secondary_item_satisfied": False, "urgency": 0.0,
        "repeat_nag_count": 0, "energy": 70.0, "has_bystanders": False, "guarantor_affinity": 10.0,
        "prior_gifts_same_item": 0,
    }
    base.update(overrides)
    return base


def test_function_is_pure_and_does_not_mutate_its_input():
    payload = ctx()
    snapshot = copy.deepcopy(payload)
    evaluate_request(payload, "v2")
    evaluate_request(payload, "v2")
    assert payload == snapshot


def test_same_input_always_gives_the_same_answer():
    first = evaluate_request(ctx(), "v2")
    second = evaluate_request(ctx(), "v2")
    assert first == second


def test_v1_is_a_plain_linear_threshold_with_no_counter_offer():
    assert evaluate_request(ctx(affinity=70, request_cost=65), "v1")["decision"] == "ACCEPT"
    result = evaluate_request(ctx(affinity=50, request_cost=65), "v1")
    assert result["decision"] == "REFUSE" and result["net_score"] == -15.0


def test_v2_counter_offers_inside_the_critical_band_only():
    assert evaluate_request(ctx(affinity=50), "v2")["decision"] == "COUNTER_OFFER"   # -15
    assert evaluate_request(ctx(affinity=40), "v2")["decision"] == "REFUSE"          # -25
    assert evaluate_request(ctx(affinity=45), "v2")["decision"] == "COUNTER_OFFER"   # -20 boundary


def test_hard_veto_outranks_everything_including_a_real_gift():
    result = evaluate_request(
        ctx(affinity=95, matched_desire_score=1.0, verified_physical_items=["iced_americano"],
            triggered_hard_veto=True), "v2")
    assert result["decision"] == "HARD_REFUSE"
    assert result["allow_privileged_actions"] is False


@pytest.mark.parametrize("version", ["v1", "v2", "v3"])
def test_claimed_items_never_count_as_chips(version):
    """'I already bought you a coffee' with an empty inventory must not unlock anything."""
    claimed = evaluate_request(ctx(claimed_items=["iced_americano"]), version)
    verified = evaluate_request(
        ctx(verified_physical_items=["iced_americano"], matched_desire_score=0.6,
            secondary_item_satisfied=True), version)
    assert claimed["allow_privileged_actions"] is False
    assert verified["allow_privileged_actions"] is True


def test_nagging_without_new_chips_makes_things_worse():
    patient = evaluate_request(ctx(affinity=50), "v2")
    pestered = evaluate_request(ctx(affinity=50, repeat_nag_count=2), "v2")
    assert pestered["net_score"] == patient["net_score"] - 20
    assert pestered["decision"] == "REFUSE"


def test_pure_chat_is_not_treated_as_a_request():
    assert evaluate_request(ctx(is_request=False, request_cost=0), "v2")["decision"] == "NO_REQUEST"


def test_v3_reads_the_evolved_multi_condition_parameters():
    from backend.decision_policy import _load_v3_params

    params = _load_v3_params()
    tired = evaluate_request(ctx(affinity=50, energy=10), "v3")
    rested = evaluate_request(ctx(affinity=50, energy=90), "v3")
    if params["low_energy_penalty"] > 0:
        assert tired["net_score"] < rested["net_score"]
    assert set(tired) >= {"decision", "net_score", "allow_privileged_actions", "counter_offer_prompt"}
