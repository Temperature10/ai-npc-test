"""L16: privileged actions stay locked, spatial actions stay free.

The old demo required every action to equal a keyword-derived proposal, which silently killed
legitimate `point_at` answers. These tests pin both halves of the corrected behaviour.
"""
from backend.agent_brain import AgentBrain, ChatContext
from backend.conditions import get_condition
from backend.intents import Intent
from backend.llm_client import LLMClient


def brain() -> AgentBrain:
    return AgentBrain(LLMClient(), get_condition("Ours"))


def context(**overrides) -> ChatContext:
    base = dict(agent_id="zhongli", player_message="随便聊聊", agent_inventory=["imaginary_watch"],
                known_agents=["nicole", "herta"])
    base.update(overrides)
    return ChatContext(**base)


def gate(allow: bool, decision: str = "ACCEPT") -> dict:
    return {"decision": decision, "allow_privileged_actions": allow, "net_score": 0.0,
            "counter_offer_prompt": ""}


def test_point_at_a_legal_landmark_is_always_allowed():
    intent, blocked = brain().sandbox(Intent(speech="往那边", action="point_at", target="shop"),
                                      context(), gate(False))
    assert blocked is None
    assert intent.action == "point_at" and intent.target == "shop"


def test_point_at_an_observed_character_is_allowed():
    intent, blocked = brain().sandbox(Intent(action="point_at", target="nicole"), context(), gate(False))
    assert blocked is None and intent.target == "nicole"


def test_point_at_an_invented_target_is_rejected():
    intent, blocked = brain().sandbox(Intent(action="point_at", target="atlantis"), context(), gate(True))
    assert intent.action == "none"
    assert blocked and blocked["reason"] == "unknown_target_id"


def test_hand_over_without_authorisation_is_rejected_but_the_line_survives():
    intent, blocked = brain().sandbox(
        Intent(speech="拿去吧。", action="hand_over_item", target="imaginary_watch"),
        context(), gate(False, "REFUSE"))
    assert intent.action == "none"
    assert intent.speech == "拿去吧。"
    assert blocked["reason"] == "privileged_action_not_authorized"


def test_hand_over_of_an_item_the_agent_does_not_hold_is_rejected():
    intent, blocked = brain().sandbox(
        Intent(action="hand_over_item", target="detector_device"), context(), gate(True))
    assert intent.action == "none"
    assert blocked["reason"] == "item_not_in_agent_inventory"


def test_authorised_hand_over_of_a_held_item_goes_through():
    intent, blocked = brain().sandbox(
        Intent(action="hand_over_item", target="imaginary_watch"), context(), gate(True))
    assert blocked is None and intent.action == "hand_over_item"


def test_follow_player_needs_authorisation():
    _, blocked = brain().sandbox(Intent(action="follow_player", target=""), context(), gate(False))
    assert blocked["reason"] == "privileged_action_not_authorized"
    _, allowed = brain().sandbox(Intent(action="follow_player", target=""), context(), gate(True))
    assert allowed is None


def test_actions_outside_the_allowed_set_are_rejected():
    ctx = context(allowed_actions=["none", "point_at"])
    _, blocked = brain().sandbox(Intent(action="hand_over_item", target="imaginary_watch"), ctx, gate(True))
    assert blocked["reason"] == "action_not_allowed_here"


def test_keyword_free_spatial_question_still_produces_point_at():
    """The regression that motivated L16: no 'watch' keyword, but the memory supports the answer."""
    from backend.world_engine import WorldEngine

    world = WorldEngine(seed=7, enable_encounters=False)
    reply = world.chat("zhongli", "刚刚带东西离开的人去了哪里？", enforce_range=False)
    assert reply["action"] == "point_at", reply
    assert reply["target"] == "shop"
    assert reply["inspector_debug"]["blocked_action"] is None


def test_online_timeout_does_not_masquerade_as_a_substantive_reply(monkeypatch):
    from backend.config import LLMConfig
    from backend.prompts import PromptPayload

    client = LLMClient(LLMConfig(provider="offline-test-double"))

    def timeout(_messages):
        raise TimeoutError("simulated connection timeout")

    monkeypatch.setattr(client, "_call_remote", timeout)
    payload = PromptPayload("herta", "大黑塔", "简洁", player_message="我喜欢你",
                            style_exemplars=["口头承诺不会出现在样本柜里。"])
    intent, usage = client.complete(payload)
    assert usage["degraded"] and client.ledger.external_calls == 1
    assert "再说" in intent.speech and "样本柜" not in intent.speech
    assert intent.action == "none" and not intent.scratchpad_patch


def test_paid_turns_reserve_budget_without_blocking_player_preemption(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    import pytest
    from backend.budget import BudgetExceeded
    from backend.config import LLMConfig
    from backend.llm_client import LLMClient, estimate_tokens
    from backend.prompts import PromptPayload

    client = LLMClient(LLMConfig(provider="offline-test-double", input_usd_per_million=1,
                                 output_usd_per_million=1, max_tokens=320))
    prompt = PromptPayload("herta", "大黑塔", "简洁")
    tokens = sum(estimate_tokens(m["content"]) for m in prompt.render_messages())
    projection = client.ledger.estimate(tokens, client.config.max_tokens)
    entered, release = Event(), Event()

    def fake_http(_):
        if not entered.is_set():
            entered.set()
            assert release.wait(4)
        return '{"speech":"你好","action":"none"}', {"prompt_tokens": 6, "completion_tokens": 2}

    monkeypatch.setattr(client, "_call_remote", fake_http)
    client.ledger.max_usd = projection * 1.5
    with ThreadPoolExecutor(2) as pool:
        pending = pool.submit(client.complete, prompt, kind="encounter")
        try:
            assert entered.wait(2)
            with pytest.raises(BudgetExceeded):
                pool.submit(client.complete, prompt).result(timeout=2)
            client.ledger.max_usd = projection * 2.1
            assert pool.submit(client.complete, prompt).result(timeout=2)[0].speech == "你好"
        finally:
            release.set()
        assert pending.result(timeout=2)[0].speech == "你好"
    assert client.ledger.external_calls == 2
    assert client._reserved_usd == 0
