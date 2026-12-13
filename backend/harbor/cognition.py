"""Port Smallville ranking and evidence links without importing its servers or network clients."""
from __future__ import annotations

from dataclasses import dataclass, field
from types import SimpleNamespace

from ..memory_store import MemoryItem, TownRetriever, tokenize
from .upstream import ga_reflect, ga_retrieve

# Importance is an authored prior, independent of the town's rehearsal strength.
POIGNANCY = {"DISPATCH": 8, "WITNESS": 6, "SEED": 4, "PLAYER_CHAT": 3, "HEARSAY": 2, "LORE": 5}


@dataclass(frozen=True)
class Node:
    node_id: str
    embedding_key: str
    last_accessed: int
    poignancy: int

    @classmethod
    def from_memory(cls, item: MemoryItem):
        return cls(item.mem_id, item.text, item.last_reinforced_tick,
                   POIGNANCY.get(item.source_type, 3))


@dataclass
class Scratch:
    recency_decay: float = .99
    recency_w: float = 1
    relevance_w: float = 1
    importance_w: float = 1
    importance_trigger_max: int = 12
    importance_trigger_curr: int = 12
    importance_ele_n: int = 0


def _persona(nodes: list[Node], scratch: Scratch):
    return SimpleNamespace(scratch=scratch, a_mem=SimpleNamespace(
        seq_event=nodes, seq_thought=[], embeddings={n.embedding_key: tokenize(n.embedding_key) for n in nodes}))


class SmallvilleRetriever:
    """The original sorts least recently accessed first. Invert only in the named variant."""
    def __init__(self, *, newest_first: bool = False):
        self.newest_first = newest_first
        self.components: dict[str, dict] = {}

    def score_candidates(self, query, candidates, current_tick, agent_turn):
        by_id = {item.mem_id: item for item in candidates}
        if len(by_id) != len(candidates):
            raise ValueError("memory ID collision")
        actor = _persona([Node.from_memory(i) for i in candidates], Scratch())
        scores = ga_retrieve.new_retrieve(actor, [query], newest_first=self.newest_first)[query]
        self.components = {
            key: {"recency": round(r, 4), "relevance": round(v, 4), "importance": round(p, 4)}
            for key, (_, r, v, p) in scores.items()
        }
        return [(data[0], by_id[key]) for key, data in scores.items()]


class AdaptiveRetriever(TownRetriever):
    """Three Smallville factors with the town's lexical and absolute-time signals.

    Permission/version filtering belongs to ResidentMemory. The routing step
    below runs on that subset and consumes the same top-k budget as ordinary hits.
    """

    def detailed_scores(self, query, candidates, current_tick, agent_turn):
        rows = super().detailed_scores(query, candidates, current_tick, agent_turn)
        for row in rows:
            relevance = (.45 * row.bm25 + .40 * row.cosine) / .85
            importance = POIGNANCY.get(row.item.source_type, 3) / 10
            row.score = (.55 * relevance + .30 * importance + .15 * row.retention) * row.cooldown
            row.factors = {"relevance": round(relevance, 4), "importance": importance}
        rows.sort(key=lambda r: (-r.score, -r.item.created_tick, r.item.mem_id))
        return rows


@dataclass
class Reflection:
    """Only use independently verified experiences. A thought cannot act as a receipt."""
    scratch: Scratch = field(default_factory=Scratch)
    evidence: dict[str, Node] = field(default_factory=dict)
    thoughts: dict[str, list[str]] = field(default_factory=dict)

    def observe(self, item: MemoryItem):
        if (item.source_type != "WITNESS" or not item.event_id or item.event_id in self.evidence
                or "fulfilled" not in item.topic_tags or not item.private_with_player):
            return
        node = Node.from_memory(item)
        self.evidence[item.event_id] = node
        self.scratch.importance_trigger_curr -= node.poignancy
        self.scratch.importance_ele_n += 1
        nodes = list(self.evidence.values())[-self.scratch.importance_ele_n:]
        actor = _persona(nodes, self.scratch)
        if not ga_reflect.reflection_trigger(actor):
            return
        # Deterministic domain rule in place of the paper's unconstrained generator.
        # Only receipts written by this NPC can increase its willingness to lend.
        self.thoughts.update(ga_reflect.generate_insights_and_evidence(
            nodes, lambda _: {"联络官两次按约回来复命，下次可以放心托付。": list(range(len(nodes)))}))
        ga_reflect.reset_reflection_counter(actor)

    def supported(self, visible: list[MemoryItem]) -> dict[str, list[str]]:
        allowed = {i.mem_id for i in visible if i.source_type == "WITNESS"
                   and "fulfilled" in i.topic_tags and i.private_with_player}
        return {k: ids for k, ids in self.thoughts.items() if set(ids) <= allowed}
