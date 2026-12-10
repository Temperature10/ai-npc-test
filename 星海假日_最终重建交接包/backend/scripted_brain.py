"""B0_scripted and the shop clerk: deterministic keyword slots over the same static briefing.

This baseline is deliberately fair - it reads exactly the briefing table every LLM condition gets,
plus the agent's own first-hand observation table - and deliberately rigid: it has no paraphrase
tolerance and no way to combine two facts.
"""
from __future__ import annotations

import re

from .intents import Intent
from .memory_store import MemoryStore
from .prompts import PromptPayload
from . import world_data

LANDMARK_PATTERN = re.compile(r"([\u4e00-\u9fff]{2,8})\s*\(([a-z_]+)\)")
WHERE_WORDS = ("哪", "怎么走", "去哪", "在哪", "带我", "位置")
EVENT_WORDS = ("活动", "演示", "品茗", "留影", "沙龙", "几点", "改期", "还在", "举办")


def _keyword_table() -> dict[str, list[str]]:
    table: dict[str, list[str]] = {}
    for entry in world_data.briefing()["landmarks"]:
        words = [entry["name"], entry["id"], *entry.get("keywords", [])]
        table[entry["id"]] = words
    return table


def _match_landmark(message: str) -> str | None:
    best: tuple[int, str] | None = None
    for landmark_id, words in _keyword_table().items():
        hits = sum(1 for word in words if word and word in message)
        if hits and (best is None or hits > best[0]):
            best = (hits, landmark_id)
    return best[1] if best else None


def _own_observations(store: MemoryStore) -> list[str]:
    return [item.text for item in store.items if item.source_type in {"WITNESS", "DISPATCH"}]


def scripted_reply(ctx, store: MemoryStore, payload: PromptPayload) -> Intent:
    message = ctx.player_message
    card = world_data.characters()[ctx.agent_id]
    style = card["persona_core"]["style_exemplars"][0]

    if any(word in message for word in EVENT_WORDS):
        for text in _own_observations(store):
            if any(key in text for key in ("改", "移至", "推迟", "临时")):
                found = LANDMARK_PATTERN.findall(text)
                if found:
                    name, lid = found[-1]
                    return Intent(speech=f"{text}", emotion="neutral", action="point_at", target=lid)
        for event in world_data.briefing()["scheduled_events"]:
            if event["title"][:2] in message or world_data.characters()[event["host"]]["name"] in message:
                return Intent(
                    speech=f"按手册，{event['title']} {event['default_time']} 在 {event['default_landmark_name']}。",
                    emotion="neutral", action="point_at", target=event["default_landmark"])
    if any(word in message for word in WHERE_WORDS):
        for text in _own_observations(store):
            found = LANDMARK_PATTERN.findall(text)
            if found and _slot_overlap(text, message) >= 2:
                name, lid = found[-1]
                return Intent(speech=text, emotion="neutral", action="point_at", target=lid)
        landmark_id = _match_landmark(message)
        if landmark_id:
            entry = next(lm for lm in world_data.briefing()["landmarks"] if lm["id"] == landmark_id)
            return Intent(speech=f"{entry['name']} ({entry['id']}) 在{entry['zone']}。{entry['adjacent_routes'][0]}",
                          emotion="neutral", action="point_at", target=landmark_id)
    if any(word in message for word in ("喜欢", "偏好", "兴趣", "在意", "口味", "爱好")):
        words = card["utility_config"].get("desire_keywords", [])
        if words:
            return Intent(speech=f"我在意的是{ '、'.join(words) }。", emotion="neutral")
    return Intent(speech=style, emotion="neutral", action="none")


def _slot_overlap(text: str, message: str) -> int:
    """Shared adjacent-character bigrams: the slot filler's whole notion of relevance."""
    def bigrams(value: str) -> set[str]:
        chars = re.findall(r"[\u4e00-\u9fff]", value)
        return {chars[i] + chars[i + 1] for i in range(len(chars) - 1)}

    return len(bigrams(text) & bigrams(message))


SHOP_LINES = {
    "greet": "嗯呢！（今日营业。）",
    "sold": "嗯嗯！（已为您打包。）",
    "poor": "嗯呐！（币不够哦。）",
    "missing": "嗯呢！（本摊没有这件商品。）",
}
