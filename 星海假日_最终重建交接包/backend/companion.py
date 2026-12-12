"""Player consent and the one active walk. No provider calls during movement."""
from __future__ import annotations

import re
from dataclasses import dataclass

from .config import FOLLOW_LEASE_TICKS, INTERACT_RANGE


def walk_request(text: str, landmarks: list[dict]) -> str:
    """Return a single permitted follow_player target. Never infer it from a quest."""
    question = re.sub(r"[\s，,。！？?!~～]", "", text)
    question = re.sub(r"^(?:请问|请|能不能|可以|麻烦|能|你能不能|你可以|你能)*", "", question)
    if re.fullmatch(r"(?:跟着?我(?:走|来)?|陪我(?:走走|逛逛|散散步|走一走|走一会儿?))(?:吧|吗|好吗|好不好)?", question):
        return "player"
    guide = re.fullmatch(r"(?:带|陪|领)我(?:去|到)(.+?)(?:吧|吗|好吗|好不好)?", question)
    if not guide:
        return ""
    place = guide[1]
    matches = [lm["id"] for lm in landmarks if place == lm["name"] or place in lm.get("keywords", [])]
    return matches[0] if len(matches) == 1 else ""


def asks_about_walk(text: str) -> bool:
    return ("一起" in text or "陪我" in text or "带我" in text) and any(
        phrase in text for phrase in ("去了哪", "去过哪", "走到哪", "到过哪", "上次去哪"))


@dataclass
class Companion:
    agent_id: str
    destination: str = ""  # Empty for free follow, otherwise a landmark ID.
    remaining_ticks: int = FOLLOW_LEASE_TICKS
    waiting: bool = False

    def next_step(self, separation: float, at_goal: bool, player_distance: float) -> str:
        if self.remaining_ticks <= 0:
            return "expired"
        self.remaining_ticks -= 1
        if not self.destination:
            return "follow"
        if at_goal and player_distance <= INTERACT_RANGE:
            return "arrived"
        # Hysteresis prevents oscillation at the boundary.
        self.waiting = at_goal or separation > (3.0 if self.waiting else 5.0)
        return "wait" if self.waiting else "guide"
