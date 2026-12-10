"""Loads the static data files once and exposes them as plain dictionaries."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from .config import DATA_DIR

CHARACTER_ORDER = ["zhongli", "hutao", "herta", "aventurine", "nicole", "pompom", "bangboo"]
LLM_AGENTS = ["zhongli", "hutao", "herta", "aventurine", "nicole", "pompom"]
SCRIPTED_AGENTS = ["bangboo"]


def _read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def characters() -> dict[str, dict]:
    cards = {}
    for agent_id in CHARACTER_ORDER:
        cards[agent_id] = _read(DATA_DIR / "characters" / f"{agent_id}.json")
    return cards


@lru_cache(maxsize=1)
def briefing() -> dict:
    return _read(DATA_DIR / "static_town_briefing.json")


@lru_cache(maxsize=1)
def mainline_quests() -> list[dict]:
    return _read(DATA_DIR / "quests" / "mainline_quests.json")["quests"]


@lru_cache(maxsize=1)
def side_quests() -> list[dict]:
    return _read(DATA_DIR / "quests" / "side_quests_c1.json")["side_quests"]


@lru_cache(maxsize=1)
def town_incidents() -> list[dict]:
    return _read(DATA_DIR / "quests" / "side_quests_c1.json").get("town_incidents", [])


@lru_cache(maxsize=1)
def travel_menu() -> dict:
    return _read(DATA_DIR / "quests" / "travel_menu_options.json")


@lru_cache(maxsize=1)
def lore_sources() -> dict:
    return _read(DATA_DIR / "lore_sources.json")


def benchmark(name: str) -> dict:
    return _read(DATA_DIR / "benchmark" / f"{name}.json")


@lru_cache(maxsize=1)
def briefing_landmark_lines() -> list[str]:
    lines = []
    for entry in briefing()["landmarks"]:
        routes = "；".join(entry["adjacent_routes"])
        keywords = "、".join(entry.get("keywords", []))
        line = f"{entry['name']} ({entry['id']})：位于{entry['zone']}，{entry['services']}"
        if keywords:
            line += f"。常被问到的说法：{keywords}"
        line += f"。路线：{routes}"
        lines.append(line)
    return lines


@lru_cache(maxsize=1)
def briefing_event_lines() -> list[str]:
    return [
        f"{event['title']}：原定 {event['default_time']} 在 {event['default_landmark_name']} 举办，"
        f"主办人是{characters()[event['host']]['name']}（{event['note']}）"
        for event in briefing()["scheduled_events"]
    ]


@lru_cache(maxsize=1)
def briefing_resident_lines() -> list[str]:
    """The usual landmark comes first so a reader can answer "where is X" from this line alone."""
    lines = [
        f"{r['name']} ({r['id']})：常驻{r['usual_landmark_name']}。{r['note']}"
        for r in briefing().get("residents", [])
    ]
    hub = briefing().get("info_hub")
    if hub:
        lines.append(f"活动告示处：{hub['landmark_name']}。{hub['note']}")
    return lines


@lru_cache(maxsize=1)
def usual_landmarks() -> dict[str, str]:
    return {r["id"]: r["usual_landmark"] for r in briefing().get("residents", [])}


@lru_cache(maxsize=1)
def scheduled_events() -> dict[str, dict]:
    return {event["event_id"]: event for event in briefing()["scheduled_events"]}


def display_name(agent_id: str) -> str:
    card = characters().get(agent_id)
    return card["name"] if card else agent_id
