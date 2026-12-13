"""Authored, private player relationships. These never compete for a retrieval slot."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import cache

from .config import DATA_DIR
from .memory_store import MemoryStore


@dataclass(frozen=True)
class PlayerIdentity:
    mem_id: str
    name: str
    title: str
    text: str

    def recognises(self, speech: str) -> bool:
        # Single-character names also occur inside 星穹列车, 空间站 and 哲学.
        if re.search(r"初次见面|我不认识你|我不记得你|不知道你是谁", speech):
            return False
        return bool(re.search(
            rf"(?:^|[^\w]|是|叫|记得|认识|{re.escape(self.title)}){re.escape(self.name)}"
            r"(?=$|[^\w]|乘客|店长|先生|朋友|哥|呀|啊|呢|嘛|吧|吗|帕|才是|就是)", speech))

    def answer(self, local_role: str, nickname: str = "") -> str:
        line = f"当然认得，你是{self.title}{self.name}，也是{local_role}。"
        if nickname and nickname != self.name:
            line += f"你让我叫你「{nickname}」。"
        return line


@cache
def _identities() -> dict[tuple[str, str], PlayerIdentity]:
    profiles = json.loads((DATA_DIR / "player_relationships.json").read_text(encoding="utf-8"))
    result = {}
    for world, profile in profiles.items():
        name, title = profile["name"], profile["title"]
        for speaker, relationship in profile["relationships"].items():
            result[speaker, world] = PlayerIdentity(
                f"player_identity:{speaker}", name, title,
                f"眼前的联络官就是我认识的{title}「{name}」。{relationship}")
    return result


def seed_player_identity(store: MemoryStore) -> None:
    """Also backfill pre-identity saves. Never restore revoked access on reload."""
    identity = _identities().get((store.agent_id, store.world_tag))
    if identity and not any(m.mem_id == identity.mem_id for m in store.items):
        store.add(identity.text, "LORE", 0, "相识时", mem_id=identity.mem_id,
                  topic_tags=["player_identity"], private_with_player=True)


def player_identity(store: MemoryStore, speaker: str, listener: str) -> PlayerIdentity | None:
    if listener != "player" or speaker != store.agent_id:
        return None
    identity = _identities().get((speaker, store.world_tag))
    if identity:
        visible, _ = store.visible(listener, include_lore=True)
        if any(m.mem_id == identity.mem_id and m.source_type == "LORE" and m.private_with_player
               and m.world_tag == store.world_tag and m.text == identity.text for m in visible):
            return identity
    return None
