"""Exercise the live game's configuration and HTTP wiring without contacting a provider."""
import json
import os

import httpx
import pytest
from fastapi.testclient import TestClient

from backend import config, server
from backend.llm_client import LLMClient
from backend.prompts import PromptPayload


def test_play_profile_selects_only_its_provider_key(tmp_path, monkeypatch):
    for name in list(os.environ):
        if name.startswith("LLM_"):
            monkeypatch.delenv(name)
    monkeypatch.setattr(config, "ROOT", tmp_path)
    (tmp_path / ".env").write_text("LLM_PROVIDER=mock\nLLM_API_KEY=other\nLLM_BASE_URL=https://example.invalid")
    (tmp_path / ".env.play").write_text("LLM_PROVIDER=deepseek\nLLM_KEY_FILE=keys.txt\nLLM_MAX_USD=0.05")
    keyfile = tmp_path / "keys.txt"
    keyfile.write_text("DeepSeek：test-only\nOpenAI: other\n", encoding="utf-8-sig")
    cfg = config.load_llm_config(for_game=True)
    assert (cfg.provider, cfg.model, cfg.api_key) == ("deepseek", "deepseek-flash", "test-only")
    assert cfg.base_url == "https://api.deepseek.com" and cfg.max_usd == 0.05
    assert config.load_llm_config().is_mock
    keyfile.unlink()
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    assert config.load_llm_config(for_game=True).is_mock


def test_key_files_support_single_keys_and_reject_ambiguous_entries(tmp_path):
    path = tmp_path / "keys.txt"
    path.write_text("test-token==\n")
    assert config._key_from_file(path, "deepseek") == "test-token=="
    for content in ("other=private", "deepseek: first\nDeepSeek: second"):
        path.write_text(content)
        with pytest.raises(ValueError, match="LLM_KEY_FILE"):
            config._key_from_file(path, "deepseek")


def test_live_chat_reports_upstream_model_and_stops_at_local_budget(monkeypatch):
    cfg = config.LLMConfig(provider="deepseek", base_url="https://api.deepseek.com",
                           model="deepseek-flash", input_usd_per_million=0.30,
                           output_usd_per_million=1.20, max_usd=0.05,
                           extra_body={"thinking": {"type": "disabled"}})
    monkeypatch.setattr(server, "load_llm_config", lambda *, for_game: cfg)
    app = server.create_app()
    world = app.state.world
    received = []

    def transport(request):
        assert request.url.path == "/chat/completions"
        received.append(json.loads(request.content))
        return httpx.Response(200, json={
            "model": "served-test-version",
            "choices": [{"message": {"content": json.dumps({"speech": "认识。我们一起做过模拟宇宙。"})}}],
            "usage": {"prompt_tokens": 1200, "completion_tokens": 30},
        })

    world.client._client = httpx.Client(base_url=cfg.base_url, transport=httpx.MockTransport(transport))
    with TestClient(app) as http:
        assert not world.enable_encounters
        with http.websocket_connect("/ws/town") as socket:
            assert socket.receive_json()["tick"] >= 0 and world.enable_encounters
        assert not world.enable_encounters
        world.teleport_player(*world.agents["herta"].pos)
        target = {"target_agent_id": "herta"}
        greeting = http.post("/api/chat", json={**target, "player_message": "我喜欢你"}).json()
        assert greeting["inspector_debug"]["retrieved_memories"] == []
        social_prompt = received[0]["messages"][0]["content"]
        assert "表达好感" in social_prompt and "大黑塔" in social_prompt
        assert all(topic not in social_prompt for topic in ("样本柜", "虚数", "探测仪", "指路", "活动表"))
        question = {**target, "player_message": "你认识阮梅吗？"}
        reply = http.post("/api/chat", json=question).json()
        history = received[1]["messages"]
        assert json.loads(history[-2]["content"])["speech"] == greeting["speech"]
        assert history[-2]["role"] == "assistant" and "JSON" in history[-1]["content"]
        assert reply["speech"].startswith("认识")
        debug = reply["inspector_debug"]
        assert (debug["provider"], debug["model"], debug["status"]) == ("deepseek", "served-test-version", "ok")
        assert debug["tokens_used"] == 1230
        assert received[0]["model"] == cfg.model and received[0]["thinking"]["type"] == "disabled"
        assert received[0]["response_format"] == {"type": "json_object"}
        world.client.ledger.max_usd = 0.000001
        assert http.post("/api/chat", json=question).status_code == 429
        assert len(received) == 2


@pytest.mark.parametrize("content", ["   ", "partial JSON", '{"speech": null}', '["unexpected"]'])
def test_invalid_deepseek_output_uses_degraded_status_and_keeps_reported_usage(monkeypatch, content):
    client = LLMClient(config.LLMConfig(provider="deepseek"))
    monkeypatch.setattr(client, "_call_remote", lambda _: (content, {"prompt_tokens": 80, "completion_tokens": 12}))
    intent, usage = client.complete(PromptPayload("herta", "大黑塔", "简洁"))
    assert usage["degraded"] and intent.action == "none" and intent.speech.strip()
    assert usage["tokens_used"] == 92
