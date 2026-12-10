"""One ledger for every model call: character replies, moderator turns, votes and baselines (L03)."""
from __future__ import annotations

from dataclasses import dataclass, field


class BudgetExceeded(RuntimeError):
    pass


@dataclass
class CallRecord:
    kind: str
    agent_id: str
    prompt_tokens: int
    completion_tokens: int
    usd: float
    latency_ms: float
    condition: str = ""


@dataclass
class BudgetLedger:
    max_usd: float = 0.0
    input_usd_per_million: float = 0.0
    output_usd_per_million: float = 0.0
    calls: list[CallRecord] = field(default_factory=list)
    external_calls: int = 0
    mock_calls: int = 0
    parent: "BudgetLedger | None" = None

    def child(self) -> "BudgetLedger":
        """Per-episode accounting that still rolls up into one run-wide spend ceiling."""
        return BudgetLedger(max_usd=self.max_usd, input_usd_per_million=self.input_usd_per_million,
                            output_usd_per_million=self.output_usd_per_million, parent=self)

    def estimate(self, prompt_tokens: int, completion_tokens: int) -> float:
        return (prompt_tokens * self.input_usd_per_million + completion_tokens * self.output_usd_per_million) / 1e6

    def check_before(self, projected_usd: float = 0.0) -> None:
        if self.parent is not None:
            self.parent.check_before(projected_usd)
        if self.max_usd > 0 and self.total_usd + projected_usd > self.max_usd:
            raise BudgetExceeded(f"budget ceiling ${self.max_usd:.4f} reached (spent ${self.total_usd:.4f})")

    def record(
        self,
        *,
        kind: str,
        agent_id: str,
        prompt_tokens: int,
        completion_tokens: int,
        latency_ms: float,
        external: bool,
        condition: str = "",
    ) -> CallRecord:
        usd = self.estimate(prompt_tokens, completion_tokens) if external else 0.0
        record = CallRecord(kind, agent_id, prompt_tokens, completion_tokens, usd, latency_ms, condition)
        self.calls.append(record)
        if external:
            self.external_calls += 1
        else:
            self.mock_calls += 1
        if self.parent is not None:
            self.parent.calls.append(record)
            if external:
                self.parent.external_calls += 1
            else:
                self.parent.mock_calls += 1
        return record

    @property
    def total_usd(self) -> float:
        return sum(call.usd for call in self.calls)

    @property
    def total_tokens(self) -> int:
        return sum(call.prompt_tokens + call.completion_tokens for call in self.calls)

    def summary(self) -> dict:
        latencies = sorted(call.latency_ms for call in self.calls)
        return {
            "total_calls": len(self.calls),
            "external_calls": self.external_calls,
            "mock_calls": self.mock_calls,
            "prompt_tokens": sum(c.prompt_tokens for c in self.calls),
            "completion_tokens": sum(c.completion_tokens for c in self.calls),
            "total_tokens": self.total_tokens,
            "estimated_usd": round(self.total_usd, 6),
            "p50_latency_ms": _percentile(latencies, 0.50),
            "p95_latency_ms": _percentile(latencies, 0.95),
        }

    def to_dict(self) -> dict:
        return {
            "max_usd": self.max_usd,
            "input_usd_per_million": self.input_usd_per_million,
            "output_usd_per_million": self.output_usd_per_million,
            "external_calls": self.external_calls,
            "mock_calls": self.mock_calls,
            "calls": [vars(call) for call in self.calls],
        }

    def load_dict(self, payload: dict) -> None:
        self.max_usd = payload.get("max_usd", self.max_usd)
        self.input_usd_per_million = payload.get("input_usd_per_million", self.input_usd_per_million)
        self.output_usd_per_million = payload.get("output_usd_per_million", self.output_usd_per_million)
        self.external_calls = payload.get("external_calls", 0)
        self.mock_calls = payload.get("mock_calls", 0)
        self.calls = [CallRecord(**entry) for entry in payload.get("calls", [])]


def _percentile(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    index = min(len(values) - 1, max(0, int(round(q * (len(values) - 1)))))
    return round(values[index], 3)
