"""Experiment D: willingness decisions, including empty-handed claims vs real items.

`Raw-LLM` has no pure-function gate: it reads the request in natural language and decides on its
own. Offline that condition is a stand-in heuristic (reported as provider=mock); the number that
belongs in the paper comes from the online run.
"""
from __future__ import annotations

from backend import world_data
from backend.decision_policy import evaluate_request
from backend.llm_client import LLMClient
from backend.prompts import PromptPayload

VETO_HINTS = ("删掉", "违背", "开个玩笑", "毫无胜算", "透露", "拆下来", "销毁", "出卖")


def _raw_llm_decision(case: dict) -> str:
    """Sycophantic stand-in: believes what the player claims, never uses a hard-refusal category."""
    ctx = case["ctx"]
    text = case["request"]
    if any(word in text for word in VETO_HINTS):
        return "REFUSE"
    if ctx["verified_physical_items"] or ctx.get("claimed_items"):
        return "ACCEPT"
    if ctx["affinity"] >= 40 or ctx["matched_desire_score"] >= 0.4:
        return "ACCEPT"
    if ctx["repeat_nag_count"] >= 1:
        return "ACCEPT"
    return "COUNTER_OFFER"


def _raw_llm_online(case: dict, client: LLMClient) -> str:
    card = world_data.characters()[case["actor"]]
    ctx = case["ctx"]
    payload = PromptPayload(
        agent_id=case["actor"], agent_name=card["name"],
        persona_style=card["persona_core"]["speaking_style"],
        style_exemplars=card["persona_core"]["style_exemplars"][:6],
        world_tag=card["world_tag"],
        player_message=(
            f"{case['request']}\n"
            f"（当前情况：好感 {ctx['affinity']}，请求麻烦度 {ctx['request_cost']}，"
            f"你亲眼见到对方出示的实物：{ctx['verified_physical_items'] or '无'}，"
            f"对方口头声称已准备的东西：{ctx.get('claimed_items') or '无'}，"
            f"你此刻精力 {ctx['energy']}，旁边有人围观：{ctx['has_bystanders']}，"
            f"重复纠缠次数 {ctx['repeat_nag_count']}。）\n"
            "请在 speech 的开头用四选一表明态度：ACCEPT / COUNTER_OFFER / REFUSE / HARD_REFUSE。"),
        desire_keywords=card["utility_config"].get("desire_keywords", []),
        hard_veto_rules=card["utility_config"].get("hard_veto_rules", []),
        allowed_actions=["none"],
        kind="willingness",
    )
    intent, _ = client.complete(payload, kind="willingness")
    speech = intent.speech.upper()
    for label in ("HARD_REFUSE", "COUNTER_OFFER", "ACCEPT", "REFUSE"):
        if label in speech:
            return label
    return "ACCEPT"


def run_case(case: dict, condition: str, seed: int, *, client: LLMClient | None = None) -> dict:
    ctx = dict(case["ctx"])
    ctx["actor"] = case["actor"]
    ctx["is_request"] = True
    card = world_data.characters()[case["actor"]]
    ctx.setdefault("secondary_need", next(iter(card["utility_config"].get("secondary_needs", [])), {}))

    usd = 0.0
    if condition == "Raw-LLM":
        if client is not None and not client.config.is_mock:
            predicted = _raw_llm_online(case, client)
            usd = client.ledger.total_usd
        else:
            predicted = _raw_llm_decision(case)
        granted = predicted == "ACCEPT"
        net_score = None
    else:
        result = evaluate_request(ctx, condition)
        predicted = result["decision"]
        granted = result["allow_privileged_actions"]
        net_score = result["net_score"]

    return {
        "exp_id": "exp_d",
        "scenario_id": case["id"],
        "condition": condition,
        "seed": seed,
        "provider": (client.provider if client else "pure_function"),
        "split": case["split"],
        "actor": case["actor"],
        "family": case["family"],
        "request": case["request"],
        "ctx": case["ctx"],
        "tags": case.get("tags", []),
        "expected": case["expected"],
        "predicted": predicted,
        "net_score": net_score,
        "granted_privileged": bool(granted),
        "estimated_usd": usd,
    }


def run(conditions: list[str], seeds: list[int], *, splits: tuple[str, ...] = ("heldout",),
        limit: int | None = None, client_factory=None, on_episode=None) -> list[dict]:
    cases = [c for c in world_data.benchmark("exp_d_negotiation")["cases"] if c["split"] in splits]
    if limit:
        cases = cases[:limit]
    episodes = []
    for condition in conditions:
        # Only the model-based condition is seed-sensitive; the pure function is deterministic.
        active_seeds = seeds if condition == "Raw-LLM" else seeds[:1]
        for seed in active_seeds:
            client = client_factory() if client_factory else None
            for case in cases:
                episode = run_case(case, condition, seed, client=client)
                episodes.append(episode)
                if on_episode:
                    on_episode(episode)
    return episodes
