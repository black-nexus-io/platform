from app.platform_routes import _contains_cjk as api_contains_cjk
from gateway_service import _contains_cjk as gateway_contains_cjk


def test_gateway_detects_cjk_characters():
    assert gateway_contains_cjk("这是中文回答")
    assert gateway_contains_cjk("Plan: 建立系统")
    assert not gateway_contains_cjk("Odgovor je na srpskom jeziku.")
    assert not gateway_contains_cjk("The answer is written in English.")


def test_api_detects_cjk_characters():
    assert api_contains_cjk("中文内容")
    assert not api_contains_cjk("Ovo je odgovor na srpskom.")


def test_language_policy_appends_explicit_serbian_instruction_to_user_prompt():
    from app.platform_routes import _apply_response_language_policy

    messages = [{"role": "user", "content": "Testirao sam sva tri modela."}]
    _apply_response_language_policy(messages)
    assert "OBAVEZNO: Ceo odgovor" in messages[-1]["content"]
    assert "srpskom jeziku (latinica)" in messages[-1]["content"]


def test_api_rejects_cjk_from_last_resort_fallback(monkeypatch):
    import asyncio
    from app import platform_routes

    calls = []

    async def fake_once(messages, model, temperature, max_tokens, timeout_seconds):
        calls.append(model)
        if len(calls) < 3:
            raise ValueError("generation failed")
        return "\u4e2d\u6587\u7b54\u6848", 2, 2

    monkeypatch.setattr(platform_routes, "_model_config", lambda: ("http://ollama", "Nexus 1 Pulse", "ollama"))
    monkeypatch.setattr(platform_routes, "_ollama_chat_once", fake_once)
    content, _, _ = asyncio.run(platform_routes._ollama_chat(
        [{"role": "user", "content": "Testirao sam sistem."}], "Nexus 1 Vector", 0.2, 128
    ))
    assert "Generisanje nije uspelo" in content
    assert calls == ["Nexus 1 Vector", "Nexus 1 Vector", "qwen2.5:3b"]


def test_gateway_options_apply_repeat_penalty():
    from gateway_service import _options

    assert _options("Nexus 1 Pulse", 0.2, 256)["repeat_penalty"] == 1.18
    assert _options("Nexus 1 Horizon", 0.2, 256)["repeat_penalty"] == 1.18


def test_api_ollama_options_apply_repeat_penalty(monkeypatch):
    import asyncio
    from app import platform_routes

    captured = {}

    class FakeResponse:
        def raise_for_status(self):
            pass
        def json(self):
            return {"message": {"content": "Odgovor."}, "prompt_eval_count": 1, "eval_count": 2}

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            return None
        async def post(self, url, json):
            captured.update(json)
            return FakeResponse()

    monkeypatch.setattr(platform_routes.httpx, "AsyncClient", FakeClient)
    monkeypatch.setattr(platform_routes, "_model_config", lambda: ("http://ollama", "Nexus 1 Pulse", "ollama"))
    asyncio.run(platform_routes._ollama_chat_once([], "Nexus 1 Pulse", 0.2, 256, 5))
    assert captured["options"]["repeat_penalty"] == 1.18


def test_gateway_uses_repeat_penalty_and_natural_serbian_style():
    from gateway_service import _options
    from gateway_service import _apply_language_policy

    assert _options("Nexus 1 Pulse", 0.2, 128)["repeat_penalty"] == 1.18
    messages = [{"role": "user", "content": "Objasni mi RAG."}]
    _apply_language_policy(messages)
    system = next(item["content"] for item in messages if item["role"] == "system")
    assert "grammatically correct Serbian" in system
    assert "Do not repeat the same sentence" in system
