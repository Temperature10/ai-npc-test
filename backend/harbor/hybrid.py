"""Local retrieval for player dialogue. Only authorized source records reach the prompt."""
from __future__ import annotations

import re
from dataclasses import replace
from functools import cache

from .. import world_data
from ..companion import asks_about_walk, walk_request
from ..lore import LoreTurn, _asks_about_town, relationship_subject, spoken_text
from ..memory_store import MemoryItem, RetrievalResult
from ..textmatch import bigrams
from ..vocab import REQUEST_WORDS
from . import embedding
from .cognition import AdaptiveRetriever
from .map import harbor
from .recall import prioritize


# Initial cutoffs for the pinned BGE model, applied before importance/time bonuses.
SEMANTIC_MIN = .50
CORE_CHARS = 220
FOLLOWUP = re.compile(r"^(?:那|所以|可是|还有|然后)?(?:她|他|它|你们|那位|这位|那件事|这件事)")


@cache
def _town():
    return harbor().briefing(untimed=True)


def _chapter(item: MemoryItem, persona: dict) -> str:
    """A chapter ID alone cannot grant access to another character's source."""
    for tag in item.topic_tags:
        if tag.startswith("lore"):
            key = tag[4:]
            if key in persona["lore_index"] and persona["lore_memories"][int(key)] == item.text:
                return key
    return ""


def core_facts(store, recalled: set[str]) -> dict[str, str]:
    """Extract short, public first-person facts. A retrieved chapter already includes its lead."""
    persona = world_data.characters()[store.agent_id]["persona_core"]
    facts = {}
    remaining = CORE_CHARS
    for item in store.visible("player", include_lore=True)[0]:
        if item.source_type != "LORE" or item.mem_id in recalled:
            continue
        chapter = persona["lore_index"].get(_chapter(item, persona), {})
        if not chapter.get("public"):
            continue
        first = re.split(r"(?<=[。！？])", item.text, maxsplit=1)[0]
        if first and len(first) <= remaining and first not in facts.values():
            facts[item.mem_id] = first
            remaining -= len(first)
    return facts


def _index_text(item, card, key):
    # Metadata expands the search key only. Return the original text as evidence.
    chapter = card["persona_core"]["lore_index"][key]
    terms = [*chapter.get("topics", ()), *chapter.get("self_names", ()),
             *chapter.get("contacts", {}).values()]
    return " ".join([card["name"], item.text, *dict.fromkeys(terms)])


def _followup_context(store, question):
    if not FOLLOWUP.match(question):
        return ""
    history = store.recent_window()
    if len(history) < 2 or history[-2]["content"].startswith("【") or history[-1]["content"].startswith("【"):
        return ""
    # Reuse the player's topic, not the answer or the passage being scored.
    for message in reversed(history[::2]):
        topic = spoken_text(message["content"], world_data.display_name(store.agent_id))
        if topic.startswith("【"):
            break
        if not FOLLOWUP.match(topic):
            subject = relationship_subject(topic)
            if subject:
                return subject if store.story_cursor else ""
            return topic[-64:]
    return ""


def _index_candidates(visible, card, lore):
    chapters = {}
    candidates = []
    for item in visible:
        if item.source_type != "LORE":
            candidates.append(item)
            continue
        key = _chapter(item, card["persona_core"])
        if not key:
            continue
        chapter = card["persona_core"]["lore_index"][key]
        if not chapter.get("public") and not (lore and lore.chapter == key):
            continue
        chapters[item.mem_id] = (key, item)
        candidates.append(replace(item, text=_index_text(item, card, key)))
    return chapters, candidates


class HybridRetriever(AdaptiveRetriever):
    """Keep the adaptive policy for dynamic events. Static knowledge has no decay."""

    def __init__(self):
        super().__init__()
        self._vectors = {}  # Scoped to one resident in one session, keyed by exact indexed text.

    def _similarities(self, query, documents):
        encoder = embedding.get_encoder()
        if encoder is None or not documents:
            return None
        missing = list(dict.fromkeys(text for text in documents if text not in self._vectors))
        vectors = encoder.encode([query, *missing])
        if vectors is None:
            return None
        self._vectors.update(zip(missing, vectors[1:]))
        return [float(self._vectors[text] @ vectors[0]) for text in documents]

    def detailed_scores(self, query, candidates, current_tick, agent_turn):
        rows = super().detailed_scores(query, candidates, current_tick, agent_turn)
        similarities = self._similarities(query, [row.item.text for row in rows])
        for index, row in enumerate(rows):
            row.factors["embedding"] = "dense" if similarities is not None else "sparse"
            if similarities is not None:
                similarity = max(0., min(1., similarities[index]))
                relevance = .4 * row.bm25 + .6 * similarity
                row.factors.update(semantic=round(similarity, 4), relevance=round(relevance, 4))
                row.score = (.55 * relevance + .30 * row.factors["importance"]
                             + .15 * row.retention) * row.cooldown
            if row.item.source_type == "LORE":
                row.score = row.factors["relevance"]
                row.cooldown = row.retention = 1.
                row.factors.pop("importance")
        rows.sort(key=lambda row: (-row.score, -row.item.created_tick, row.item.mem_id))
        return rows

    def search(self, store, query, tick, limit, *, lore, epistemic_filter):
        card = world_data.characters()[store.agent_id]
        question = spoken_text(query, card["name"])
        # Preserve navigation and transaction priority when the user also mentions a story.
        personal = not (_asks_about_town(question, _town()) or asks_about_walk(question)
                        or walk_request(question, _town()["landmarks"])
                        or any(key in question for key in REQUEST_WORDS))
        visible, blocked = store.visible("player", epistemic_filter=epistemic_filter, include_lore=personal)
        chapters, candidates = _index_candidates(visible, card, lore)
        previous = _followup_context(store, question) if not lore and personal else ""
        search_text = f"{previous} {question}" if previous else question
        rows = self.detailed_scores(search_text, candidates, tick, store.turn)
        events, stories = [], []
        subject = relationship_subject(question) if "认识" in question else ""
        for row in rows:
            if previous:
                row.factors["context"] = True
            key, original = chapters.get(row.item.mem_id, ("", row.item))
            row.item = original
            hinted = key and ((lore and lore.chapter == key) or (previous and key == store.story_cursor))
            # One character (often a pronoun) is insufficient without an authored match.
            if subject and not hinted and (len(subject) < 2 or subject not in re.sub("[·・•]", "", original.text)):
                continue
            if not key:
                events.append(row)
            elif hinted:
                stories.insert(0, row)
            elif subject or self._relevant(row, search_text):
                stories.append(row)

        prioritize(query, events, store.notices, store.relays)
        chosen = [row for row in events if row.factors.get("route") or self._relevant(row, search_text)]
        turn = None
        if stories and not (chosen and chosen[0].factors.get("route")):
            first = stories[0]
            key, _ = chapters[first.item.mem_id]
            turn = lore if lore and lore.chapter == key else LoreTurn(key, detail=bool(subject or previous))
            first.factors["route"] = "lore"
            chosen.insert(0, first)
        unique = {}
        for row in chosen:
            unique.setdefault((row.item.source_type, row.item.text), row)
            if len(unique) == limit:
                break
        return RetrievalResult(list(unique.values()), blocked, len(candidates), lore=turn)

    @staticmethod
    def _relevant(row, query):
        overlap = bigrams(query) & bigrams(row.item.text)
        if row.item.source_type == "LORE":
            # One incidental pair (e.g. 今天) cannot by itself trigger a whole story.
            return len(overlap) >= 2 or row.factors.get("semantic", 0) >= SEMANTIC_MIN
        return bool(overlap) or row.cosine >= .18 or row.factors.get("semantic", 0) >= SEMANTIC_MIN
