"""Turns a world snapshot into one validated character turn.

Flow per utterance:
  retrieve (with the epistemic filter) -> build payload -> willingness gate (pure function)
  -> model call (surrogate or remote) -> action sandbox -> scratchpad patch -> inspector debug.

The sandbox splits actions the way L16 demands: handing over items or following the player needs
the gate's permission *and* a real inventory entry, while point_at / move_to / post_starbook are
free for the model as long as the target id exists.
"""
from __future__ import annotations

from .companion import walk_request

import re
from dataclasses import dataclass, field

from .conditions import Condition
from .decision_policy import evaluate_request
from .intents import PRIVILEGED_ACTIONS, Intent
from .llm_client import LLMClient
from .lore import is_affection, is_greeting, player_topic, relationship_subject, select_chapter, spoken_text, stated_player_name
from .memory_store import MemoryStore
from .player_identity import player_identity
from .prompts import PromptPayload
from .scripted_brain import scripted_reply
from .textmatch import mentions_topic
from . import world_data

from .vocab import NAG_WORDS, REQUEST_WORDS, URGENT_WORDS  # noqa: F401  (NAG_WORDS re-exported)
CLAIM_PATTERN = re.compile(r"(已经|早就|刚才|刚刚)?(给你|替你|帮你)?(买|带|准备)好?了?")


@dataclass
class ChatContext:
    agent_id: str
    listener: str = "player"
    player_message: str = ""
    game_time: str = ""
    day: int = 1
    tick: int = 0
    location_label: str = ""
    player_inventory: list[str] = field(default_factory=list)
    offered_item_id: str | None = None
    agent_inventory: list[str] = field(default_factory=list)
    affinity: float = 20.0
    energy: float = 100.0
    has_bystanders: bool = False
    guarantor_affinity: float = 0.0
    repeat_nag_count: int = 0
    prior_gifts_same_item: int = 0
    unlocked_clues: list[str] = field(default_factory=list)
    known_agents: list[str] = field(default_factory=list)
    allowed_actions: list[str] = field(default_factory=lambda: ["none", "move_to", "point_at", "post_starbook",
                                                                "follow_player", "hand_over_item"])
    quest_hint: str = ""
    quest_urgency: float = 0.0
    quest_authorized: bool = False
    scheduled_activity: str = ""


@dataclass
class ChatResult:
    intent: Intent
    inspector: dict
    gate: dict
    usage: dict
    blocked_action: dict | None = None
    scratchpad_applied: dict = field(default_factory=dict)
    followup_delivered: bool = False


class AgentBrain:
    def __init__(self, client: LLMClient, condition: Condition, *, town: dict | None = None) -> None:
        self.client = client
        self.condition = condition
        # A briefing belongs to one world. Never swap the module cache between sessions.
        self.town = world_data.briefing() if town is None else town

    # -- willingness -------------------------------------------------------
    def build_gate_ctx(self, ctx: ChatContext) -> dict:
        card = world_data.characters()[ctx.agent_id]
        utility = card["utility_config"]
        message = ctx.player_message
        is_request = any(word in message for word in REQUEST_WORDS)
        walk = ""
        if ctx.listener == "player" and not ctx.offered_item_id and not is_request:
            walk = walk_request(spoken_text(message, card["name"]), self.town["landmarks"])
            is_request = bool(walk)
        verified_offer = [ctx.offered_item_id] if ctx.offered_item_id and ctx.offered_item_id in ctx.player_inventory else []
        claimed: list[str] = []
        for item_id, label in _item_labels().items():
            if item_id in message or (label and label[:2] in message):
                if item_id in ctx.player_inventory:
                    if item_id not in verified_offer:
                        verified_offer.append(item_id)
                else:
                    claimed.append(item_id)
        desire_hits = sum(1 for word in utility.get("desire_keywords", []) if word in message)
        clue_hit = any(clue in message for clue in ctx.unlocked_clues)
        matched = 0.0
        secondary_ids = {need["item_id"] for need in utility.get("secondary_needs", [])}
        if verified_offer:
            matched = 0.6 if secondary_ids & set(verified_offer) else 0.4
        elif clue_hit:
            matched = 0.5
        elif desire_hits:
            matched = 0.2 * min(2, desire_hits)
        veto = any(rule in message for rule in utility.get("hard_veto_rules", []))
        cost = 0.0
        if is_request:
            cost = 65.0 if any(key in message for key in ("探测仪", "怀表", "关键", "器材", "藏品")) else 45.0
            if walk or any(key in message for key in ("指路", "怎么走", "带路", "问个路")):
                cost = 15.0
        secondary_need = next(iter(utility.get("secondary_needs", [])), {})
        urgency = 25.0 if any(word in message for word in URGENT_WORDS) else 0.0
        urgency = max(urgency, ctx.quest_urgency)
        if ctx.quest_authorized:
            matched = max(matched, 0.8)
        if urgency > 0:
            is_request = is_request or bool(ctx.quest_urgency)
        return {
            "actor": ctx.agent_id,
            "walk": walk,
            "is_request": is_request,
            "affinity": ctx.affinity,
            "request_cost": cost,
            "matched_desire_score": matched,
            "verified_physical_items": verified_offer,
            "claimed_items": claimed,
            "triggered_hard_veto": veto,
            "secondary_item_satisfied": bool(secondary_ids & set(verified_offer)),
            "urgency": urgency,
            "repeat_nag_count": ctx.repeat_nag_count,
            "energy": ctx.energy,
            "has_bystanders": ctx.has_bystanders,
            "guarantor_affinity": ctx.guarantor_affinity,
            "prior_gifts_same_item": ctx.prior_gifts_same_item,
            "secondary_need": secondary_need,
        }

    def _gate(self, ctx: ChatContext) -> dict:
        gate_ctx = self.build_gate_ctx(ctx)
        mode = self.condition.decision_gate_mode
        if mode == "rule_item_id":
            allow = bool(gate_ctx["verified_physical_items"]) and gate_ctx["matched_desire_score"] >= 0.4
            decision = "ACCEPT" if allow else ("NO_REQUEST" if not gate_ctx["is_request"] else "REFUSE")
            result = {"decision": decision, "net_score": 0.0, "counter_offer_prompt": "",
                      "allow_privileged_actions": allow, "reason": "B0 规则查验物品ID",
                      "verified_item": (gate_ctx["verified_physical_items"] or [None])[0],
                      "secondary_need": gate_ctx["secondary_need"]}
        elif mode == "raw_llm":
            # No pure-function gate: whatever the model asks for is permitted as long as the item is real.
            result = {"decision": "RAW_LLM", "net_score": 0.0, "counter_offer_prompt": "",
                      "allow_privileged_actions": True, "reason": "基线无门控，交由模型自行判断",
                      "verified_item": (gate_ctx["verified_physical_items"] or [None])[0],
                      "secondary_need": gate_ctx["secondary_need"]}
        else:
            result = evaluate_request(gate_ctx, mode)
        result["version"] = mode
        result["ctx"] = gate_ctx
        return result

    # -- prompt ------------------------------------------------------------
    def build_payload(self, ctx: ChatContext, store: MemoryStore, gate: dict) -> tuple[PromptPayload, dict]:
        card = world_data.characters()[ctx.agent_id]
        persona = card["persona_core"]
        retrieval_debug: dict = {"retrieved_memories": [], "blocked_memories": [], "considered": 0}
        memories: list[dict] = []
        lore = None
        player_chat = ctx.listener == "player"
        question = spoken_text(ctx.player_message, card["name"])
        greeting = is_greeting(question)
        social_turn = player_chat and not ctx.offered_item_id and (greeting or is_affection(ctx.player_message, card["name"]))
        identity = player_identity(store, ctx.agent_id, ctx.listener)
        topic = ""
        if player_chat and not ctx.offered_item_id and not ctx.quest_hint:
            topic = player_topic(question)
            if identity and relationship_subject(question) in (identity.name, identity.title + identity.name):
                topic = "identity"
        if self.condition.enable_state_rag and not (social_turn or topic):
            if (ctx.listener == "player" and not ctx.offered_item_id and not ctx.quest_hint
                    and not gate["ctx"]["is_request"]):
                lore = select_chapter(card, ctx.player_message, store.story_cursor, store.recent_window(),
                                      town=self.town)
            result = store.retrieve(
                ctx.player_message, ctx.tick, listener=ctx.listener,
                epistemic_filter=self.condition.epistemic_filter, lore=lore)
            lore = result.lore
            memories = [
                {"text": entry.item.prompt_text(), "source_type": entry.item.source_type,
                 "shared_walk": "shared_walk" in entry.item.topic_tags,
                 "score": round(entry.score, 4), "created_tick": entry.item.created_tick,
                 "game_time": entry.item.game_time}
                for entry in result.memories
            ]
            retrieval_debug = result.inspector()
        use_history = player_chat and self.condition.memory_mode in {"window8", "tiered", "naive_rag"}
        history = store.recent_window() if use_history and topic != "identity" else []
        scratchpad = store.scratchpad.render() if player_chat and self.condition.tiered_scratchpad else ""
        if (social_turn or topic) and scratchpad:
            term = store.scratchpad.address_term
            scratchpad = f"称呼：{term}" if term else ""
        followup = ""
        if (player_chat and self.condition.tiered_scratchpad and self.condition.cross_day_followup
                and not lore and not topic and (not social_turn or greeting)):
            followup = store.cross_day_followup(ctx.day)
        town = self.town
        payload = PromptPayload(
            agent_id=ctx.agent_id,
            agent_name=card["name"],
            persona_style=persona["speaking_style"],
            style_exemplars=persona["style_exemplars"][:8],
            world_tag=card["world_tag"],
            game_time=ctx.game_time,
            location_label=ctx.location_label,
            scheduled_activity=ctx.scheduled_activity,
            social_turn=social_turn,
            player_topic=topic,
            player_role=town["player_role"] if player_chat else "",
            player_identity=identity,
            player_message=ctx.player_message,
            listener=ctx.listener,
            briefing_lines=world_data.briefing_landmark_lines(town) if self.condition.inject_briefing else [],
            scheduled_event_lines=world_data.briefing_event_lines(town) if self.condition.inject_briefing else [],
            resident_lines=world_data.briefing_resident_lines(town) if self.condition.inject_briefing else [],
            memories=memories,
            scratchpad=scratchpad,
            maintain_scratchpad=player_chat and self.condition.tiered_scratchpad and topic != "identity",
            followup_open_loop=followup,
            history=history,
            allowed_actions=self._allowed_actions(ctx, gate),
            walk_target=gate["ctx"].get("walk", ""),
            legal_landmarks=[{"id": lm["id"], "name": lm["name"]} for lm in town["landmarks"]],
            known_agents=[{"id": a, "name": world_data.display_name(a)} for a in ctx.known_agents],
            info_hub_id=(town.get("info_hub", {}).get("landmark", "") if self.condition.inject_briefing else ""),
            facility_index=(
                [{"id": lm["id"], "name": lm["name"], "services": lm["services"],
                  "keywords": [lm["name"], lm["zone"], lm["services"], *lm.get("keywords", [])]}
                 for lm in town["landmarks"]] if self.condition.inject_briefing else []),
            event_index=(
                [{"event_id": e["event_id"], "title": e["title"], "host": e["host"],
                  "host_name": world_data.display_name(e["host"]), "landmark": e["default_landmark"],
                  "time": e["default_time"]}
                 for e in town["scheduled_events"]] if self.condition.inject_briefing else []),
            resident_index=(
                [{"id": r["id"], "name": r["name"], "usual_landmark": r["usual_landmark"]}
                 for r in town.get("residents", [])] if self.condition.inject_briefing else []),
            inventory_items=[{"id": i, "label": _item_labels().get(i, i)} for i in ctx.agent_inventory],
            gate={k: gate[k] for k in ("decision", "net_score", "allow_privileged_actions", "counter_offer_prompt")},
            desire_keywords=card["utility_config"].get("desire_keywords", []),
            hard_veto_rules=card["utility_config"].get("hard_veto_rules", []),
            secondary_need=next(iter(card["utility_config"].get("secondary_needs", [])), {}),
            quest_hint=ctx.quest_hint,
            lore=lore,
        )
        return payload, retrieval_debug

    # -- sandbox -----------------------------------------------------------
    @staticmethod
    def _allowed_actions(ctx: ChatContext, gate: dict) -> list[str]:
        if gate.get("ctx", {}).get("walk"):
            return [a for a in ctx.allowed_actions if a in {"none", "point_at", "follow_player"}]
        if "ctx" in gate:
            return [a for a in ctx.allowed_actions if a != "follow_player"]
        return ctx.allowed_actions

    def sandbox(self, intent: Intent, ctx: ChatContext, gate: dict) -> tuple[Intent, dict | None]:
        action = intent.action
        target = intent.target
        if action == "none" or not action:
            return intent, None
        if action not in self._allowed_actions(ctx, gate):
            return _strip(intent), {"action": action, "target": target, "reason": "action_not_allowed_here"}
        if action in PRIVILEGED_ACTIONS:
            if not gate.get("allow_privileged_actions"):
                return _strip(intent), {"action": action, "target": target, "reason": "privileged_action_not_authorized"}
            if action == "follow_player":
                expected = gate.get("ctx", {}).get("walk", "player")
                if (target or "player") != expected:
                    return _strip(intent), {"action": action, "target": target, "reason": "walk_target_mismatch"}
            if action == "hand_over_item":
                if target not in ctx.agent_inventory:
                    return _strip(intent), {"action": action, "target": target, "reason": "item_not_in_agent_inventory"}
            return intent, None
        # Non-privileged spatial / expressive actions: the model decides, we only check the id (L16).
        legal_landmarks = {lm["id"] for lm in self.town["landmarks"]}
        if action in {"point_at", "move_to"}:
            if target in legal_landmarks or target in ctx.known_agents:
                return intent, None
            return _strip(intent), {"action": action, "target": target, "reason": "unknown_target_id"}
        if action == "post_starbook":
            return intent, None
        return _strip(intent), {"action": action, "target": target, "reason": "unsupported_action"}

    # -- main --------------------------------------------------------------
    def respond(self, ctx: ChatContext, store: MemoryStore) -> ChatResult:
        gate = self._gate(ctx)
        payload, retrieval_debug = self.build_payload(ctx, store, gate)
        if self.condition.use_llm:
            intent, usage = self.client.complete(payload, kind="chat")
        else:
            intent = scripted_reply(ctx, store, payload, town=self.town)
            usage = {"prompt_tokens": 0, "completion_tokens": 0, "tokens_used": 0, "latency_ms": 0.0,
                     "usd": 0.0, "provider": "scripted", "degraded": False}
            self.client.ledger.record(kind="scripted", agent_id=ctx.agent_id, prompt_tokens=0,
                                      completion_tokens=0, latency_ms=0.0, external=False,
                                      condition=self.client.condition)
        identity_fallback = False
        if payload.player_topic == "identity":
            # A recognition question cannot change the player's name, issue a receipt or move anyone.
            intent.scratchpad_patch = {}
            intent.action, intent.target = "none", ""
            if payload.player_identity and not payload.player_identity.recognises(intent.speech):
                intent.speech = payload.identity_reply()
                identity_fallback = True
        intent, blocked = self.sandbox(intent, ctx, gate)
        if ctx.listener == "player" and not usage.get("degraded"):
            if not payload.lore or intent.action != "none":
                store.story_cursor = None
            else:
                store.story_cursor = payload.lore.chapter

        applied: dict = {}
        if payload.maintain_scratchpad and not usage.get("degraded"):
            if is_affection(ctx.player_message, payload.agent_name):
                intent.scratchpad_patch.pop("preferences", None)
            if suggestion := intent.scratchpad_patch.pop("address_term", ""):
                name = stated_player_name(ctx.player_message)
                if name and isinstance(suggestion, str) and name in suggestion:
                    intent.scratchpad_patch["address_term"] = name
            applied = self._apply_patch(ctx, store, intent.scratchpad_patch)
        followup_delivered = False
        if payload.followup_open_loop and mentions_topic(payload.followup_open_loop, intent.speech):
            store.clear_followup()
            followup_delivered = True
        store.scratchpad.last_chat_day = ctx.day

        inspector = {
            "mode": self.condition.name,
            **({"identity_fallback": True} if identity_fallback else {}),
            "provider": usage.get("provider"),
            **({"model": usage["model"]} if usage.get("model") else {}),
            "retrieved_memories": retrieval_debug["retrieved_memories"],
            "blocked_memories": retrieval_debug["blocked_memories"],
            "memories_considered": retrieval_debug["considered"],
            "scratchpad": store.scratchpad.to_dict(),
            "scratchpad_applied": applied,
            "followup_prompted": bool(payload.followup_open_loop),
            "followup_delivered": followup_delivered,
            "decision_gate": {
                "version": gate.get("version"),
                "decision": gate.get("decision"),
                "net_score": gate.get("net_score"),
                "allow_privileged_actions": gate.get("allow_privileged_actions"),
                "verified_item": gate.get("verified_item"),
                "reason": gate.get("reason"),
                "formula": _formula(gate.get("ctx", {})),
            },
            "blocked_action": blocked,
            "latency_ms": usage.get("latency_ms"),
            "tokens_used": usage.get("tokens_used"),
            "status": "degraded" if usage.get("degraded") else "ok",
        }
        return ChatResult(intent=intent, inspector=inspector, gate=gate, usage=usage,
                          blocked_action=blocked, scratchpad_applied=applied,
                          followup_delivered=followup_delivered)

    def _apply_patch(self, ctx, store, patch):
        return store.scratchpad.apply_patch(patch, ctx.day)


def _strip(intent: Intent) -> Intent:
    intent.action = "none"
    intent.target = ""
    return intent


def _formula(ctx: dict) -> str:
    if not ctx:
        return ""
    return (f"好感{ctx.get('affinity', 0):.0f} + 50×匹配{ctx.get('matched_desire_score', 0):.2f} "
            f"+ 紧急{ctx.get('urgency', 0):.0f} − 成本{ctx.get('request_cost', 0):.0f} "
            f"− 纠缠{ctx.get('repeat_nag_count', 0)}×10")


def _item_labels() -> dict[str, str]:
    from .config import ITEM_LABELS

    return ITEM_LABELS
