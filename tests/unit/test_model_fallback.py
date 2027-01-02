from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from fastapi import HTTPException

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "services" / "model-gateway"))
sys.path.insert(0, str(ROOT / "apps" / "api"))

import gateway_service  # noqa: E402
from app import platform_routes  # noqa: E402


def test_gateway_retries_empty_primary_with_qwen(monkeypatch) -> None:
    calls: list[tuple[str, str, float | None]] = []

    async def fake_complete(
        messages, local_model, model, temperature, max_tokens, timeout_seconds=None
    ):
        calls.append((local_model, model, timeout_seconds))
        if model == "Nexus 1 Vector":
            raise HTTPException(status_code=502, detail="empty primary")
        return "Qwen fallback answer", {"prompt_tokens": 10, "completion_tokens": 8}, []

    monkeypatch.setattr(gateway_service, "_complete_with_tools", fake_complete)
    content, usage, _ = asyncio.run(
        gateway_service._complete_with_fallback(
            [{"role": "user", "content": "test"}],
            "gemma3:4b",
            "Nexus 1 Vector",
            0.3,
            128,
        )
    )

    assert content == "Qwen fallback answer"
    assert usage["completion_tokens"] == 8
    assert calls[0][0:2] == ("gemma3:4b", "Nexus 1 Vector")
    assert calls[1][0:2] == ("gemma3:4b", "Nexus 1 Vector")
    assert calls[2][0:2] == ("qwen2.5:3b", "Nexus 1 Pulse")


def test_api_retries_empty_primary_with_direct_qwen(monkeypatch) -> None:
    calls: list[str] = []

    async def fake_once(messages, model, temperature, max_tokens, timeout_seconds):
        calls.append(model)
        if len(calls) == 1:
            raise ValueError("empty primary")
        return "Qwen fallback answer", 12, 9

    monkeypatch.setattr(
        platform_routes, "_model_config",
        lambda: ("http://ollama", "Nexus 1 Pulse", "ollama"),
    )
    monkeypatch.setattr(platform_routes, "_ollama_chat_once", fake_once)

    content, prompt_tokens, completion_tokens = asyncio.run(
        platform_routes._ollama_chat(
            [{"role": "user", "content": "test"}],
            "Nexus 1 Vector",
            0.3,
            128,
        )
    )

    assert content == "Qwen fallback answer"
    assert (prompt_tokens, completion_tokens) == (12, 9)
    assert calls == ["Nexus 1 Vector", "Nexus 1 Vector"]


def test_api_gateway_fallback_uses_pulse_alias(monkeypatch) -> None:
    calls: list[str] = []

    async def fake_once(messages, model, temperature, max_tokens, timeout_seconds):
        calls.append(model)
        if len(calls) == 1:
            raise ValueError("cold start timeout")
        return "Fallback answer", 5, 4

    monkeypatch.setattr(
        platform_routes, "_model_config",
        lambda: ("http://gateway", "Nexus 1 Pulse", "openai-compatible"),
    )
    monkeypatch.setattr(platform_routes, "_ollama_chat_once", fake_once)

    content, _, _ = asyncio.run(
        platform_routes._ollama_chat(
            [{"role": "user", "content": "test"}],
            "Nexus 1 Horizon",
            0.3,
            128,
        )
    )

    assert content == "Fallback answer"
    assert calls == ["Nexus 1 Horizon", "Nexus 1 Horizon"]


def test_api_language_policy_limits_thought_process_and_locks_language() -> None:
    messages = [{"role": "user", "content": "Objasni mi RAG i kako radi."}]
    platform_routes._apply_response_language_policy(messages)
    system = messages[0]["content"]
    assert "same language" in system
    assert "at most three short high-level bullets" in system
    assert "Never repeat, paraphrase or preview the answer" in system


def test_gateway_routes_vector_horizon_and_bhs_to_gemma() -> None:
    assert gateway_service._resolve_model("Nexus 1 Vector") == "gemma3:4b"
    assert gateway_service._resolve_model("Nexus 1 Horizon") == "gemma3:4b"
    assert gateway_service._resolve_model(
        "Nexus 1 Pulse", [{"role": "user", "content": "Objasni mi kako radi sistem."}]
    ) == "gemma3:4b"
    assert gateway_service._resolve_model(
        "Nexus 1 Pulse", [{"role": "user", "content": "Explain how this system works."}]
    ) == "qwen2.5:3b"


def test_ollama_keepalive_defaults_to_one_model_for_low_ram() -> None:
    from pathlib import Path
    source = (Path(__file__).resolve().parents[2] / "services" / "model-gateway" / "ollama_proxy.py").read_text(encoding="utf-8")
    assert 'os.getenv("OLLAMA_KEEPALIVE_MODELS", "gemma3:4b")' in source
