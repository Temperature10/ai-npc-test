"""The structured intent every model turn must produce, plus tolerant parsing of raw JSON."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

EMOTIONS = ("neutral", "happy", "disdain", "thinking")
ACTIONS = ("none", "move_to", "point_at", "follow_player", "hand_over_item", "post_starbook")
PRIVILEGED_ACTIONS = ("hand_over_item", "follow_player")
SCRATCHPAD_SLOTS = ("address_term", "preferences", "recent_status", "open_loop")


@dataclass
class Intent:
    speech: str = ""
    emotion: str = "neutral"
    action: str = "none"
    target: str = ""
    scratchpad_patch: dict = field(default_factory=dict)
    starbook_text: str = ""

    vote: bool | None = None
    proposed_plan: dict | None = None

    def to_dict(self) -> dict:
        return {
            **({"approve": self.vote} if self.vote is not None else {}),
            **({"final_plan": self.proposed_plan} if self.proposed_plan else {}),
            "speech": self.speech,
            "emotion": self.emotion,
            "action": self.action,
            "target": self.target,
            "scratchpad_patch": dict(self.scratchpad_patch),
        }


def parse_intent(raw: str | dict) -> Intent:
    payload: dict = {}
    if isinstance(raw, dict):
        payload = raw
    else:
        text = (raw or "").strip()
        if text.startswith("```"):
            text = re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", text).strip()
        try:
            payload = json.loads(text)
        except json.JSONDecodeError:
            match = re.search(r"\{.*\}", text, re.S)
            if match:
                try:
                    payload = json.loads(match.group(0))
                except json.JSONDecodeError:
                    payload = {}
            if not payload:
                return Intent(speech=text[:200] or "……")
    emotion = str(payload.get("emotion", "neutral")).strip().lower()
    action = str(payload.get("action", "none")).strip().lower()
    patch_raw = payload.get("scratchpad_patch") or {}
    patch = {k: str(v) for k, v in patch_raw.items() if k in SCRATCHPAD_SLOTS and isinstance(v, (str, int, float))} \
        if isinstance(patch_raw, dict) else {}
    return Intent(
        speech=str(payload.get("speech", "")).strip(),
        vote=payload["approve"] if isinstance(payload.get("approve"), bool) else None,
        proposed_plan=payload["final_plan"] if isinstance(payload.get("final_plan"), dict) else None,
        emotion=emotion if emotion in EMOTIONS else "neutral",
        action=action if action in ACTIONS else "none",
        target=str(payload.get("target", "") or "").strip(),
        scratchpad_patch=patch,
        starbook_text=str(payload.get("starbook_text", "") or "").strip(),
    )
