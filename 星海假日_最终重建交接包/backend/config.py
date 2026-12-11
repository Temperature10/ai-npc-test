"""Paths, tunables and runtime configuration for the Starsea Holiday backend."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
SAVE_DIR = ROOT / "saves"
RESULT_DIR = ROOT / "results"

TICK_SECONDS = 0.2
MINUTES_PER_TICK = 1
DAY_START_HOUR = 9
INTERACT_RANGE = 2.5
WITNESS_RANGE = 8.0
WITNESS_SCAN_EVERY = 10
ENCOUNTER_RANGE = 3.0
ENCOUNTER_PAIR_COOLDOWN_TICKS = 450
MAX_CONCURRENT_NPC_CHATS = 1
FOLLOW_LEASE_TICKS = 300
REST_ENERGY_THRESHOLD = 20.0
NPC_SPEED = 1.5
PLAYER_SPEED = 3.6
PLAYER_SPRINT_SPEED = 6.4
CHAT_WINDOW_TURNS = 8
SCRATCHPAD_CHAR_LIMIT = 150
MENTION_COOLDOWN_TURNS = 10
MENTION_COOLDOWN_FACTOR = 0.2
EBBINGHAUS_TAU0 = 500.0
RETRIEVAL_TOP_K = 3
LLM_TIMEOUT_SECONDS = 5.0

SHOP_STOCK = {
    "tea_snack": {"label": "清茶佐餐茶点", "price": 50},
    "iced_americano": {"label": "冰美式", "price": 30},
}
ITEM_LABELS = {
    "tea_snack": "清茶佐餐茶点",
    "iced_americano": "冰美式",
    "imaginary_watch": "虚数怀表",
    "detector_device": "跨界探测仪",
    "geology_report": "青灰星砂地质记录",
}
START_COINS = 200


REASONING_MODEL_PATTERN = re.compile(r"^(o[134]|gpt-5|gpt-6)", re.IGNORECASE)
REASONING_TOKEN_BUDGET = 900


@dataclass
class LLMConfig:
    """Resolved from the environment so every entry point shares one source of truth."""

    provider: str = "mock"
    base_url: str = ""
    api_key: str = ""
    model: str = ""
    input_usd_per_million: float = 0.0
    output_usd_per_million: float = 0.0
    max_usd: float = 0.0
    temperature: float = 0.2
    max_tokens: int = 320
    timeout_seconds: float = LLM_TIMEOUT_SECONDS
    extra_body: dict = field(default_factory=dict)

    @property
    def is_mock(self) -> bool:
        return self.provider == "mock"

    @property
    def is_reasoning_model(self) -> bool:
        """Reasoning models reject `max_tokens` and a custom `temperature`, and spend part of
        their completion allowance on hidden reasoning tokens."""
        return bool(REASONING_MODEL_PATTERN.match(self.model or ""))

    def request_body(self, messages: list[dict]) -> dict:
        body: dict = {"model": self.model, "messages": messages,
                      "response_format": {"type": "json_object"}, "stream": False}
        if self.is_reasoning_model:
            body["max_completion_tokens"] = max(self.max_tokens, REASONING_TOKEN_BUDGET)
        else:
            body["max_tokens"] = self.max_tokens
            body["temperature"] = self.temperature
        body.update(self.extra_body)
        return body


PROVIDER_PRESETS = {
    "deepseek": {
        "base_url": "https://api.deepseek.com",
        "model": "deepseek-flash",
        # Reserve at the peak cache-miss rate. Actual cached/off-peak usage can cost less.
        "input_usd_per_million": 0.30,
        "output_usd_per_million": 1.20,
        "extra_body": {"thinking": {"type": "disabled"}},
    },
    "openai": {"base_url": "https://api.openai.com/v1", "model": "gpt-4o-mini",
               "input_usd_per_million": 0.15, "output_usd_per_million": 0.60},
    "qwen": {"base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1", "model": "qwen-plus",
             "input_usd_per_million": 0.40, "output_usd_per_million": 1.20},
    "moonshot": {"base_url": "https://api.moonshot.cn/v1", "model": "moonshot-v1-8k",
                 "input_usd_per_million": 1.70, "output_usd_per_million": 1.70},
    "zhipu": {"base_url": "https://open.bigmodel.cn/api/paas/v4", "model": "glm-4-flash",
              "input_usd_per_million": 0.10, "output_usd_per_million": 0.10},
}


def _read_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def _key_from_file(path: Path, provider: str) -> str:
    text = path.read_text(encoding="utf-8-sig").strip()
    token = r"[A-Za-z0-9._~+/-]+=*"
    if re.fullmatch(token, text):
        return text
    label = re.escape(provider)
    entries = re.findall(
        rf"""(?im)^[ \t]*{label}(?:[_ -]?api[_ -]?key)?[ \t]*[:：=][ \t]*["']?({token})["']?[ \t]*$""",
        text,
    )
    if len(entries) != 1:
        raise ValueError(f"LLM_KEY_FILE 需要一行独立密钥，或一条明确标记为 {provider} 的密钥。")
    return entries[0]


def load_llm_config(overrides: dict[str, str] | None = None, *, for_game: bool = False) -> LLMConfig:
    profile = ROOT / ".env.play"
    env = _read_env_file(profile if for_game and profile.is_file() else ROOT / ".env")
    env.update({k: v for k, v in os.environ.items() if k.startswith("LLM_")})
    env.update(overrides or {})

    provider = (env.get("LLM_PROVIDER") or "mock").strip().lower() or "mock"
    preset = PROVIDER_PRESETS.get(provider, {})
    api_key = env.get("LLM_API_KEY", "").strip()
    key_file = env.get("LLM_KEY_FILE", "").strip()
    if provider != "mock" and not api_key and key_file:
        candidate = Path(key_file).expanduser()
        if not candidate.is_absolute():
            candidate = ROOT / candidate
        api_key = _key_from_file(candidate, provider)

    def number(name: str, fallback: float) -> float:
        raw = env.get(name, "").strip()
        try:
            return float(raw) if raw else float(fallback)
        except ValueError:
            return float(fallback)

    # The live game degrades after 5 s to keep the world responsive (L08); benchmark runs raise
    # this so a slow reply is measured rather than silently replaced by a fallback line.
    timeout = number("LLM_TIMEOUT_SECONDS", LLM_TIMEOUT_SECONDS)
    return LLMConfig(
        provider=provider,
        timeout_seconds=timeout,
        base_url=(env.get("LLM_BASE_URL") or preset.get("base_url", "")).rstrip("/"),
        api_key=api_key,
        model=env.get("LLM_MODEL") or preset.get("model", ""),
        input_usd_per_million=number("LLM_INPUT_USD_PER_MILLION", preset.get("input_usd_per_million", 0.0)),
        output_usd_per_million=number("LLM_OUTPUT_USD_PER_MILLION", preset.get("output_usd_per_million", 0.0)),
        max_usd=number("LLM_MAX_USD", 0.0),
        extra_body=dict(preset.get("extra_body", {})),
    )
