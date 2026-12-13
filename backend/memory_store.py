"""Epistemic-Bounded Tiered Memory.

Cold layer : MemoryItem + a pluggable BaseColdRetriever (BM25 + character bigram cosine +
             Ebbinghaus retention, with a 10-turn mention cooldown).
Hot layer  : an 8-turn dialogue window plus a 150-character resident scratchpad that is
             updated through `scratchpad_patch` riding along on the normal reply (0 extra calls).
Access     : seen_by / world_tag / private_with_player are enforced *before* scoring, and every
             block is reported so the Inspector panel can show why a memory was withheld (L07).
"""
from __future__ import annotations

from .companion import asks_about_walk

import math
import re
from dataclasses import asdict, dataclass, field
from typing import Iterable, Literal, Protocol

from .config import (
    CHAT_WINDOW_TURNS,
    EBBINGHAUS_TAU0,
    MENTION_COOLDOWN_FACTOR,
    MENTION_COOLDOWN_TURNS,
    RETRIEVAL_TOP_K,
    SCRATCHPAD_CHAR_LIMIT,
)
from .lore import LoreTurn, player_topic, stated_player_name

SourceType = Literal["LORE", "SEED", "WITNESS", "HEARSAY", "PLAYER_CHAT", "DISPATCH"]
HEARSAY_PREFIX = "[道听途说，未经亲眼证实]: "
PUBLIC = "PUBLIC"
DIRECT_HIT_COSINE = 0.12
CJK = re.compile(r"[\u4e00-\u9fff]")
LATIN = re.compile(r"[a-zA-Z0-9#]+")


def tokenize(text: str) -> list[str]:
    """Single CJK characters + adjacent bigrams + latin words: <1 ms, zero external index."""
    tokens: list[str] = []
    chars = CJK.findall(text)
    tokens.extend(chars)
    tokens.extend(chars[i] + chars[i + 1] for i in range(len(chars) - 1))
    tokens.extend(word.lower() for word in LATIN.findall(text))
    return tokens


@dataclass
class MemoryItem:
    mem_id: str
    game_time: str
    created_tick: int
    text: str
    source_type: SourceType
    world_tag: str = PUBLIC
    seen_by: list[str] = field(default_factory=list)
    private_with_player: bool = False
    confidant: str = "player"       # who the secret was shared with; anyone else is a third party
    strength: float = 1.0
    last_reinforced_tick: int = 0
    last_mentioned_turn: int = -9999
    topic_tags: list[str] = field(default_factory=list)

    # Stable provenance across retellings. Older saves omit these optional fields.
    event_id: str = ""
    event_day: int = 0
    event_location: str = ""

    def retention(self, current_tick: int) -> float:
        elapsed = max(0, current_tick - self.last_reinforced_tick)
        return math.exp(-elapsed / (EBBINGHAUS_TAU0 * max(0.2, self.strength)))

    def prompt_text(self) -> str:
        return (HEARSAY_PREFIX + self.text) if self.source_type == "HEARSAY" else self.text

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict) -> "MemoryItem":
        return cls(**payload)


@dataclass
class ScoredMemory:
    item: MemoryItem
    score: float
    bm25: float
    cosine: float
    retention: float
    cooldown: float
    # Optional diagnostics from other rankers. Keep baseline inspector rows unchanged.
    factors: dict = field(default_factory=dict)


class BaseColdRetriever(Protocol):
    """Swap in a LoCoMo / RSI-Mem reranker without touching the world engine."""

    def score_candidates(
        self, query: str, candidates: list[MemoryItem], current_tick: int, agent_turn: int
    ) -> list[tuple[float, MemoryItem]]:
        ...


class TownRetriever:
    """Default cold retriever: 0.45*BM25 + 0.40*bigram cosine + 0.15*Ebbinghaus, x0.2 if just mentioned."""

    k1 = 1.4
    b = 0.72

    def __init__(self, use_cooldown: bool = True, use_retention: bool = True) -> None:
        self.use_cooldown = use_cooldown
        self.use_retention = use_retention

    def detailed_scores(
        self, query: str, candidates: list[MemoryItem], current_tick: int, agent_turn: int
    ) -> list[ScoredMemory]:
        if not candidates:
            return []
        query_tokens = tokenize(query)
        docs = [tokenize(item.text) for item in candidates]
        lengths = [len(d) or 1 for d in docs]
        avg_len = sum(lengths) / len(lengths)
        doc_freq: dict[str, int] = {}
        for doc in docs:
            for token in set(doc):
                doc_freq[token] = doc_freq.get(token, 0) + 1
        total_docs = len(docs)

        raw: list[tuple[float, float, float, float, MemoryItem]] = []
        for item, doc, length in zip(candidates, docs, lengths):
            counts: dict[str, int] = {}
            for token in doc:
                counts[token] = counts.get(token, 0) + 1
            bm25 = 0.0
            for token in set(query_tokens):
                if token not in counts:
                    continue
                idf = math.log(1 + (total_docs - doc_freq[token] + 0.5) / (doc_freq[token] + 0.5))
                tf = counts[token]
                bm25 += idf * (tf * (self.k1 + 1)) / (tf + self.k1 * (1 - self.b + self.b * length / avg_len))
            cosine = _cosine(query_tokens, doc)
            retention = item.retention(current_tick) if self.use_retention else 1.0
            cooldown = 1.0
            if self.use_cooldown and (agent_turn - item.last_mentioned_turn) < MENTION_COOLDOWN_TURNS:
                cooldown = MENTION_COOLDOWN_FACTOR
            raw.append((bm25, cosine, retention, cooldown, item))

        max_bm25 = max((r[0] for r in raw), default=0.0) or 1.0
        best_cosine = max((r[1] for r in raw), default=0.0)
        scored = []
        for bm25, cosine, retention, cooldown, item in raw:
            # The cooldown exists to stop an agent volunteering the same anecdote over and over.
            # It must not gag the single best match when the player asks about it directly.
            if cooldown < 1.0 and cosine >= DIRECT_HIT_COSINE and cosine >= best_cosine:
                cooldown = 1.0
            score = (0.45 * (bm25 / max_bm25) + 0.40 * cosine + 0.15 * retention) * cooldown
            scored.append(ScoredMemory(item, score, bm25 / max_bm25, cosine, retention, cooldown))
        scored.sort(key=lambda s: (-s.score, s.item.mem_id))
        return scored

    def score_candidates(
        self, query: str, candidates: list[MemoryItem], current_tick: int, agent_turn: int
    ) -> list[tuple[float, MemoryItem]]:
        return [(s.score, s.item) for s in self.detailed_scores(query, candidates, current_tick, agent_turn)]


def _cosine(a: Iterable[str], b: Iterable[str]) -> float:
    va: dict[str, int] = {}
    vb: dict[str, int] = {}
    for token in a:
        va[token] = va.get(token, 0) + 1
    for token in b:
        vb[token] = vb.get(token, 0) + 1
    if not va or not vb:
        return 0.0
    shared = set(va) & set(vb)
    dot = sum(va[t] * vb[t] for t in shared)
    na = math.sqrt(sum(v * v for v in va.values()))
    nb = math.sqrt(sum(v * v for v in vb.values()))
    return dot / (na * nb) if na and nb else 0.0


@dataclass
class PlayerScratchpad:
    """Letta-style resident note: four slots, 150 characters, lives in the system prompt."""

    address_term: str = ""
    preferences: str = ""
    recent_status: str = ""
    open_loop: str = ""
    last_chat_day: int = 0
    open_loop_day: int = 0
    pending_followup: bool = False

    def apply_patch(self, patch: dict | None, current_day: int) -> dict:
        applied: dict[str, str] = {}
        if not patch:
            return applied
        for slot in ("address_term", "preferences", "recent_status", "open_loop"):
            value = patch.get(slot)
            if not isinstance(value, str):
                continue
            value = value.strip()
            if not value or value == getattr(self, slot):
                continue
            # Mem0-style conflict overwrite: the newest statement replaces the stale slot outright.
            setattr(self, slot, value[:SCRATCHPAD_CHAR_LIMIT])
            applied[slot] = getattr(self, slot)
            if slot == "open_loop":
                self.open_loop_day = current_day
                self.pending_followup = True
        self._enforce_budget()
        return applied

    def _enforce_budget(self) -> None:
        while self.render_length() > SCRATCHPAD_CHAR_LIMIT:
            for slot in ("recent_status", "preferences", "open_loop", "address_term"):
                value = getattr(self, slot)
                if len(value) > 8:
                    setattr(self, slot, value[:-4])
                    break
            else:
                break

    def render_length(self) -> int:
        return len(self.render().replace("\n", ""))

    def render(self) -> str:
        rows = []
        if self.address_term:
            rows.append(f"称呼：{self.address_term}")
        if self.preferences:
            rows.append(f"最新偏好：{self.preferences}")
        if self.recent_status:
            rows.append(f"近况：{self.recent_status}")
        if self.open_loop:
            rows.append(f"未完话题：{self.open_loop}")
        return "\n".join(rows)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict) -> "PlayerScratchpad":
        pad = cls(**payload)
        old_term = pad.address_term.strip(" ，。！？!?")
        if player_topic(old_term) == "identity" or old_term in {"谁", "什么名字"}:
            pad.address_term = ""
        elif name := stated_player_name(old_term):
            pad.address_term = name
        return pad


@dataclass
class RetrievalResult:
    memories: list[ScoredMemory]
    blocked: list[dict]
    considered: int
    lore: LoreTurn | None = None

    def texts(self) -> list[str]:
        return [m.item.prompt_text() for m in self.memories]

    def inspector(self) -> dict:
        return {
            "retrieved_memories": [
                {"id": e.item.mem_id, "text": e.item.prompt_text(), "score": round(e.score, 4),
                 "source": e.item.source_type, "bm25": round(e.bm25, 3), "cosine": round(e.cosine, 3),
                 "retention": round(e.retention, 3), "cooldown": e.cooldown, "rank": i + 1, **e.factors}
                for i, e in enumerate(self.memories)
            ],
            "blocked_memories": self.blocked,
            "considered": self.considered,
        }


class MemoryStore:
    """One store per agent: cold memories, the 8-turn window and the resident scratchpad."""

    def __init__(self, agent_id: str, world_tag: str, retriever: BaseColdRetriever | None = None) -> None:
        self.agent_id = agent_id
        self.world_tag = world_tag
        self.retriever: BaseColdRetriever = retriever or TownRetriever()
        self.items: list[MemoryItem] = []
        self.window: list[dict] = []
        self.story_cursor: str | None = None
        self.scratchpad = PlayerScratchpad()
        self.turn = 0
        self._counter = 0

    # -- writes ------------------------------------------------------------
    def add(
        self,
        text: str,
        source_type: SourceType,
        tick: int,
        game_time: str,
        *,
        world_tag: str | None = None,
        seen_by: list[str] | None = None,
        private_with_player: bool = False,
        confidant: str = "player",
        strength: float | None = None,
        topic_tags: list[str] | None = None,
        mem_id: str | None = None,
        event_id: str = "", event_day: int = 0, event_location: str = "",
    ) -> MemoryItem:
        self._counter += 1
        if strength is None:
            # Witnessed events and dispatches are what the town runs on; backstory is background.
            strength = {"WITNESS": 2.0, "DISPATCH": 2.5, "SEED": 1.5, "LORE": 1.0}.get(source_type, 1.0)
        item = MemoryItem(
            mem_id=mem_id or f"{self.agent_id}-{self._counter:04d}",
            game_time=game_time,
            created_tick=tick,
            text=text,
            source_type=source_type,
            world_tag=world_tag or (PUBLIC if source_type in {"WITNESS", "HEARSAY", "PLAYER_CHAT", "DISPATCH"} else self.world_tag),
            seen_by=list(seen_by if seen_by is not None else [self.agent_id]),
            private_with_player=private_with_player,
            confidant=confidant,
            strength=strength,
            last_reinforced_tick=tick,
            topic_tags=list(topic_tags or []),
            event_id=event_id, event_day=event_day, event_location=event_location,
        )
        self.items.append(item)
        return item

    def remember_exchange(self, player_text: str, agent_text: str) -> None:
        self.window.append({"role": "user", "content": player_text})
        self.window.append({"role": "assistant", "content": agent_text})
        del self.window[: max(0, len(self.window) - CHAT_WINDOW_TURNS * 2)]
        self.turn += 1

    # -- reads -------------------------------------------------------------
    def visible(self, listener: str, *, epistemic_filter: bool = True,
                include_lore: bool = False) -> tuple[list[MemoryItem], list[dict]]:
        """`listener` is who the agent is talking to ("player" or another agent id).

        Backstory (LORE) has its own narrative cursor and stays out of situational retrieval;
        otherwise a character's life story outranks the thing they watched happen this morning."""
        allowed: list[MemoryItem] = []
        blocked: list[dict] = []
        for item in self.items:
            if item.source_type == "LORE" and not include_lore:
                continue
            if not epistemic_filter:
                allowed.append(item)
                continue
            if self.agent_id not in item.seen_by:
                blocked.append({"id": item.mem_id, "reason": "not_in_seen_by", "text": "记忆内容已隐藏"})
                continue
            if item.world_tag not in (PUBLIC, self.world_tag):
                blocked.append({"id": item.mem_id, "reason": "cross_world_tag", "text": "记忆内容已隐藏"})
                continue
            if item.private_with_player and listener != item.confidant:
                blocked.append({"id": item.mem_id, "reason": "private_with_player", "text": "记忆内容已隐藏"})
                continue
            allowed.append(item)
        return allowed, blocked

    def retrieve(
        self,
        query: str,
        current_tick: int,
        *,
        listener: str = "player",
        epistemic_filter: bool = True,
        top_k: int = RETRIEVAL_TOP_K,
        reinforce: bool = True,
        include_lore: bool = False,
        lore: LoreTurn | None = None,
    ) -> RetrievalResult:
        candidates, blocked = self.visible(listener, epistemic_filter=epistemic_filter,
                                           include_lore=include_lore or lore is not None)
        if lore is not None:
            tag = f"lore{lore.chapter}"
            candidates = [item for item in candidates if item.source_type != "LORE" or tag in item.topic_tags]
        if isinstance(self.retriever, TownRetriever):
            detailed = self.retriever.detailed_scores(query, candidates, current_tick, self.turn)
        else:
            scored = self.retriever.score_candidates(query, candidates, current_tick, self.turn)
            detailed = [ScoredMemory(item, score, 0.0, 0.0, item.retention(current_tick), 1.0)
                        for score, item in scored]
        if lore is not None:
            # Reserve one of the existing slots for the chapter the player is discussing.
            # Rank only after permission filtering. Card text never bypasses the memory store.
            detailed.sort(key=lambda entry: entry.item.source_type != "LORE")
        if asks_about_walk(query):
            detailed.sort(key=lambda entry: -entry.item.created_tick - 1
                          if "shared_walk" in entry.item.topic_tags else 0)
        chosen = detailed[:top_k]
        if reinforce:
            for entry in chosen:
                if entry.item.last_mentioned_turn == self.turn:
                    continue
                entry.item.strength = min(8.0, entry.item.strength + 0.5)
                entry.item.last_reinforced_tick = current_tick
                entry.item.last_mentioned_turn = self.turn
        return RetrievalResult(memories=chosen, blocked=blocked, considered=len(candidates),
                               lore=lore if chosen and chosen[0].item.source_type == "LORE" else None)

    def recent_window(self) -> list[dict]:
        return list(self.window)

    def cross_day_followup(self, current_day: int) -> str:
        """Non-empty when the player returns on a later day with an unfinished promise (L18)."""
        if not self.scratchpad.open_loop or not self.scratchpad.pending_followup:
            return ""
        if current_day <= (self.scratchpad.open_loop_day or self.scratchpad.last_chat_day):
            return ""
        return self.scratchpad.open_loop

    def clear_followup(self) -> None:
        self.scratchpad.pending_followup = False
        self.scratchpad.open_loop = ""

    # -- persistence -------------------------------------------------------
    def to_dict(self) -> dict:
        return {
            "agent_id": self.agent_id,
            "world_tag": self.world_tag,
            "items": [item.to_dict() for item in self.items],
            "window": self.window,
            "story_cursor": self.story_cursor,
            "scratchpad": self.scratchpad.to_dict(),
            "turn": self.turn,
            "counter": self._counter,
        }

    def load_dict(self, payload: dict) -> None:
        self.items = [MemoryItem.from_dict({"seen_by": [self.agent_id], **entry})
                      for entry in payload.get("items", [])]
        self.window = list(payload.get("window", []))
        self.story_cursor = payload.get("story_cursor")
        self.scratchpad = PlayerScratchpad.from_dict(payload.get("scratchpad", {}))
        self.turn = payload.get("turn", 0)
        self._counter = payload.get("counter", len(self.items))

    def snapshot(self) -> dict:
        return self.to_dict()

    def clone_from(self, snapshot: dict) -> None:
        self.load_dict(snapshot)
