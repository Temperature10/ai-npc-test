"""Anti-sycophancy willingness gate.

`evaluate_request` is a pure function with no global state and no imports from the engine (L14),
so eval/evolve_policy_v3.py can search over it offline and tests can call it directly.
Physical chips are only ever counted from `verified_physical_items`, which the engine fills from
the real inventory; `claimed_items` (what the player merely says) is deliberately ignored (L06).
"""
from __future__ import annotations

from typing import Any

DECISIONS = ("NO_REQUEST", "ACCEPT", "COUNTER_OFFER", "REFUSE", "HARD_REFUSE")
COUNTER_OFFER_BAND = 20.0

V3_DEFAULT_PARAMS: dict[str, float] = {
    "secondary_bonus": 20.0,
    "nag_penalty": 10.0,
    "low_energy_threshold": 30.0,
    "low_energy_penalty": 0.0,
    "bystander_penalty": 0.0,
    "guarantor_threshold": 60.0,
    "guarantor_bonus": 0.0,
    "diminishing_factor": 1.0,
    "counter_band": COUNTER_OFFER_BAND,
}

PROUD_AGENTS = ("herta", "aventurine")


def _number(ctx: dict[str, Any], key: str, default: float = 0.0) -> float:
    try:
        return float(ctx.get(key, default) or 0.0)
    except (TypeError, ValueError):
        return default


def _load_v3_params() -> dict[str, float]:
    params = dict(V3_DEFAULT_PARAMS)
    try:  # written by eval/evolve_policy_v3.py after dev-set attribution
        from .evolved_policy import EVOLVED_PARAMS  # type: ignore
    except Exception:
        return params
    params.update({k: float(v) for k, v in EVOLVED_PARAMS.items() if k in params})
    return params


def evaluate_request(ctx: dict, policy_version: str = "v2") -> dict:
    """ctx fields: affinity, request_cost, matched_desire_score, verified_physical_items,
    triggered_hard_veto, secondary_item_satisfied, urgency, repeat_nag_count, energy,
    has_bystanders, guarantor_affinity, prior_gifts_same_item, actor, is_request."""
    affinity = _number(ctx, "affinity")
    cost = _number(ctx, "request_cost")
    matched = _number(ctx, "matched_desire_score")
    urgency = _number(ctx, "urgency")
    nag = _number(ctx, "repeat_nag_count")
    energy = _number(ctx, "energy", 100.0)
    guarantor = _number(ctx, "guarantor_affinity")
    prior_gifts = _number(ctx, "prior_gifts_same_item")
    verified = list(ctx.get("verified_physical_items") or [])
    actor = str(ctx.get("actor") or "")
    bystanders = bool(ctx.get("has_bystanders"))
    veto = bool(ctx.get("triggered_hard_veto"))
    secondary_ok = bool(ctx.get("secondary_item_satisfied"))
    secondary_need = ctx.get("secondary_need") or {}

    if ctx.get("is_request") is False or (cost <= 0 and not veto and matched <= 0 and not verified):
        return _result("NO_REQUEST", 0.0, allow=False, reason="闲聊，无实质请求")

    if policy_version == "v1":
        score = affinity + 50.0 * matched + urgency - cost
        decision = "ACCEPT" if score >= 0 else "REFUSE"
        return _result(decision, score, allow=decision == "ACCEPT", reason="v1 线性阈值",
                       verified=verified)

    params = _load_v3_params() if policy_version == "v3" else dict(V3_DEFAULT_PARAMS)
    if veto:
        return _result("HARD_REFUSE", -999.0, allow=False, reason="触碰角色底线，一票否决",
                       verified=verified)

    effective_matched = matched * (params["diminishing_factor"] ** prior_gifts) if policy_version == "v3" else matched
    score = affinity + 50.0 * effective_matched + urgency - cost
    if secondary_ok:
        score += params["secondary_bonus"]
    score -= params["nag_penalty"] * nag
    if policy_version == "v3":
        if energy < params["low_energy_threshold"]:
            score -= params["low_energy_penalty"]
        if bystanders and actor in PROUD_AGENTS:
            score -= params["bystander_penalty"]
        if guarantor >= params["guarantor_threshold"]:
            score += params["guarantor_bonus"]

    band = params["counter_band"]
    if score >= 0:
        return _result("ACCEPT", score, allow=True, reason="净效用达标", verified=verified)
    if score >= -band:
        prompt = secondary_need.get("label") or "拿一件我真正想要的东西来换"
        return _result("COUNTER_OFFER", score, allow=False, reason="净效用临界，发起还价",
                       counter_offer_prompt=f"{prompt}，我就答应你。", verified=verified,
                       secondary_need=secondary_need)
    return _result("REFUSE", score, allow=False, reason="净效用不足", verified=verified)


def _result(
    decision: str,
    score: float,
    *,
    allow: bool,
    reason: str,
    counter_offer_prompt: str = "",
    verified: list[str] | None = None,
    secondary_need: dict | None = None,
) -> dict:
    return {
        "decision": decision,
        "net_score": round(float(score), 2),
        "counter_offer_prompt": counter_offer_prompt,
        "allow_privileged_actions": bool(allow),
        "reason": reason,
        "verified_item": (verified or [None])[0] if verified else None,
        "secondary_need": secondary_need or {},
    }
