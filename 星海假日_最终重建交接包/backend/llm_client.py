"""One client for both the offline surrogate and any OpenAI-compatible JSON-mode endpoint."""
from __future__ import annotations

import json
import time
from threading import Lock

from .budget import BudgetLedger
from .config import LLMConfig, load_llm_config
from .intents import Intent, parse_intent
from .mock_brain import generate_chat_intent, generate_roundtable_intent
from .prompts import PromptPayload, RoundtablePayload


def estimate_tokens(text: str) -> int:
    """Chinese averages ~1 token per character, latin ~1 per 4 characters."""
    cjk = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")
    return int(cjk + (len(text) - cjk) / 4) + 1


class LLMClient:
    def __init__(self, config: LLMConfig | None = None, ledger: BudgetLedger | None = None) -> None:
        self.config = config or load_llm_config()
        self.ledger = ledger or BudgetLedger(
            max_usd=self.config.max_usd,
            input_usd_per_million=self.config.input_usd_per_million,
            output_usd_per_million=self.config.output_usd_per_million,
        )
        self.condition = ""
        self._client = None
        self._accounting_lock = Lock()
        self._reserved_usd = 0.0
        self.last_error = ""

    @property
    def provider(self) -> str:
        return self.config.provider

    # -- public API --------------------------------------------------------
    def complete(self, payload: PromptPayload | RoundtablePayload, *, kind: str = "chat") -> tuple[Intent, dict]:
        started = time.perf_counter()
        messages = payload.render_messages()
        prompt_tokens = sum(estimate_tokens(m["content"]) for m in messages)
        degraded = False
        reserved = 0.0

        if self.config.is_mock:
            intent = (
                generate_roundtable_intent(payload) if isinstance(payload, RoundtablePayload)
                else generate_chat_intent(payload)
            )
            completion_tokens = estimate_tokens(json.dumps(intent.to_dict(), ensure_ascii=False))
            external = False
        else:
            token_cap = self.config.max_tokens
            if self.config.is_reasoning_model:
                token_cap = self.config.request_body(messages)["max_completion_tokens"]
            reserved = self.ledger.estimate(prompt_tokens, token_cap)
            with self._accounting_lock:
                self.ledger.check_before(self._reserved_usd + reserved)
                self._reserved_usd += reserved
            try:
                try:
                    content, usage = self._call_remote(messages)
                    intent = parse_intent(content)
                    prompt_tokens = usage.get("prompt_tokens", prompt_tokens)
                    completion_tokens = usage.get("completion_tokens", estimate_tokens(content))
                except Exception as exc:  # graceful degradation, never crash the world (L08)
                    self.last_error = f"{type(exc).__name__}: {exc}"
                    intent = self._fallback_intent(payload)
                    completion_tokens = estimate_tokens(intent.speech)
                    degraded = True
                external = True
            except BaseException:
                with self._accounting_lock:
                    self._reserved_usd -= reserved
                raise

        latency_ms = (time.perf_counter() - started) * 1000
        # Only the budget check and settlement are serialized. Player chat can send its
        # own request while the preempted street conversation is still in flight.
        with self._accounting_lock:
            self._reserved_usd -= reserved
            record = self.ledger.record(
                kind=kind, agent_id=payload.agent_id, prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens, latency_ms=latency_ms, external=external,
                condition=self.condition,
            )
        usage_info = {
            "prompt_tokens": record.prompt_tokens,
            "completion_tokens": record.completion_tokens,
            "tokens_used": record.prompt_tokens + record.completion_tokens,
            "latency_ms": round(latency_ms, 2),
            "usd": record.usd,
            "provider": self.config.provider,
            "degraded": degraded,
        }
        return intent, usage_info

    # -- remote ------------------------------------------------------------
    def _ensure_client(self):
        with self._accounting_lock:
            if self._client is None:
                import httpx

                self._client = httpx.Client(
                    base_url=self.config.base_url,
                    timeout=self.config.timeout_seconds,
                    headers={"Authorization": f"Bearer {self.config.api_key}", "Content-Type": "application/json"},
                )
        return self._client

    def _call_remote(self, messages: list[dict]) -> tuple[str, dict]:
        client = self._ensure_client()
        body = self.config.request_body(messages)
        response = client.post("/chat/completions", json=body)
        if response.status_code == 400:
            body = self._adapt_body(body, response.json())
            response = client.post("/chat/completions", json=body)
        response.raise_for_status()
        data = response.json()
        content = data["choices"][0]["message"]["content"]
        usage = data.get("usage") or {}
        return content, {
            "prompt_tokens": usage.get("prompt_tokens", 0),
            "completion_tokens": usage.get("completion_tokens", 0),
            "reasoning_tokens": (usage.get("completion_tokens_details") or {}).get("reasoning_tokens", 0),
        }

    @staticmethod
    def _adapt_body(body: dict, error: dict) -> dict:
        """Endpoints disagree about `max_tokens` vs `max_completion_tokens` and about whether a
        custom temperature is allowed. Retry once with whatever the server said it wants."""
        detail = (error.get("error") or {})
        param = detail.get("param") or ""
        message = detail.get("message", "")
        adapted = dict(body)
        if param == "max_tokens" or "max_completion_tokens' instead" in message:
            adapted["max_completion_tokens"] = max(adapted.pop("max_tokens", 320), 900)
        if param == "temperature" or "does not support" in message and "temperature" in message:
            adapted.pop("temperature", None)
        if param == "response_format":
            adapted.pop("response_format", None)
        return adapted

    def _fallback_intent(self, payload: PromptPayload | RoundtablePayload) -> Intent:
        line = payload.style_exemplars[0] if payload.style_exemplars else "……让我缓一缓。"
        return Intent(speech=line, emotion="neutral", action="none")

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None
