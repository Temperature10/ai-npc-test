"""The switch matrix every experiment shares. One backend, no per-baseline code paths."""
from __future__ import annotations

from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Condition:
    name: str = "Ours"
    use_llm: bool = True
    inject_briefing: bool = True
    enable_state_rag: bool = True
    epistemic_filter: bool = True
    tiered_scratchpad: bool = True
    mention_cooldown: bool = True
    decision_gate_mode: str = "v2"      # rule_item_id | raw_llm | v1 | v2 | v3
    memory_mode: str = "tiered"          # tiered | window8 | naive_rag | none
    cross_day_followup: bool = True

    def with_(self, **kwargs) -> "Condition":
        return replace(self, **kwargs)


CONDITIONS: dict[str, Condition] = {
    "B0_scripted": Condition(
        name="B0_scripted", use_llm=False, inject_briefing=True, enable_state_rag=False,
        epistemic_filter=True, tiered_scratchpad=False, mention_cooldown=False,
        decision_gate_mode="rule_item_id", memory_mode="none", cross_day_followup=False),
    "B1_static": Condition(
        name="B1_static", use_llm=True, inject_briefing=True, enable_state_rag=False,
        epistemic_filter=True, tiered_scratchpad=False, mention_cooldown=False,
        decision_gate_mode="raw_llm", memory_mode="none", cross_day_followup=False),
    "B2_unfiltered": Condition(
        name="B2_unfiltered", use_llm=True, inject_briefing=True, enable_state_rag=True,
        epistemic_filter=False, tiered_scratchpad=False, mention_cooldown=False,
        decision_gate_mode="raw_llm", memory_mode="naive_rag", cross_day_followup=False),
    "Ours": Condition(name="Ours"),
    # Experiment C memory ablations keep everything else identical.
    "Window8": Condition(
        name="Window8", enable_state_rag=False, tiered_scratchpad=False, mention_cooldown=False,
        memory_mode="window8", cross_day_followup=False),
    "Naive-RAG": Condition(
        name="Naive-RAG", enable_state_rag=True, tiered_scratchpad=False, mention_cooldown=False,
        memory_mode="naive_rag", cross_day_followup=False),
    "Tiered": Condition(name="Tiered"),
    # Experiment A ablations isolating a single switch at a time.
    "Ours-noRAG": Condition(name="Ours-noRAG", enable_state_rag=False, memory_mode="none"),
    "Ours-noFilter": Condition(name="Ours-noFilter", epistemic_filter=False),
}


# The C1 matched pair differs only in access to current, visible state.
CONDITIONS["C1_retrieval"] = CONDITIONS["B1_static"].with_(
    name="C1_retrieval", enable_state_rag=True)


def get_condition(name: str) -> Condition:
    if name not in CONDITIONS:
        raise KeyError(f"unknown condition {name!r}; available: {sorted(CONDITIONS)}")
    return CONDITIONS[name]
