"""Private OpenAI-compatible facade for the self-hosted Ollama runtime."""

from __future__ import annotations

import json
import os
import re
import time
import uuid
from collections.abc import AsyncIterator
from typing import Any

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse, JSONResponse
from nexus_tools import TOOL_DEFINITIONS, execute_tool
from pydantic import BaseModel, Field

load_dotenv(override=True)
app = FastAPI(title="BLACK NEXUS Internal Model Gateway", docs_url=None, redoc_url=None)


@app.middleware("http")
async def require_gateway_key(request: Request, call_next):
    if request.url.path.startswith("/v1/"):
        expected = os.getenv("GATEWAY_API_KEY", "")
        supplied = request.headers.get("authorization", "")
        if not expected or supplied != f"Bearer {expected}":
            return JSONResponse(status_code=401, content={"detail": "Unauthorized"})
    return await call_next(request)


class Message(BaseModel):
    role: str = Field(pattern="^(system|user|assistant)$")
    content: str | list[dict[str, Any]] = Field(...)


class ChatRequest(BaseModel):
    model: str | None = None
    messages: list[Message] = Field(min_length=1, max_length=100)
    temperature: float = Field(default=0.7, ge=0, le=2)
    max_tokens: int = Field(default=768, ge=1, le=8192)
    stream: bool = False


MODEL_ALIASES = {
    "Nexus 1 Pulse": "qwen2.5:3b",
    "Nexus 1 Vector": "gemma3:4b",
    "Nexus 1 Horizon": "qwen2.5:3b",
}
MODEL_CONTEXT = {"Nexus 1 Pulse": 2048, "Nexus 1 Vector": 3072, "Nexus 1 Horizon": 2048}
TOOL_LABELS = {
    "web_search": "WEB SEARCH",
    "url_fetch": "URL FETCH",
    "safe_calculator": "SAFE CALCULATOR",
    "data_analyzer": "DATA ANALYZER",
}


def _config() -> tuple[str, str]:
    base = os.getenv("MODEL_GATEWAY_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
    default = os.getenv("NEXUS_DEFAULT_MODEL", "Nexus 1 Pulse")
    return base, default


def _upstream_headers() -> dict[str, str]:
    token = os.getenv("OLLAMA_PROXY_TOKEN", "")
    return {"Authorization": f"Bearer {token}"} if token else {}


def _resolve_model(model: str) -> str:
    return MODEL_ALIASES.get(model, model)


def _message_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\\n".join(str(part.get("text", "")) for part in content if isinstance(part, dict) and part.get("type") == "text")
    return ""


def _ollama_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    converted = []
    for item in messages:
        content = item.get("content", "")
        if not isinstance(content, list):
            converted.append(dict(item))
            continue
        text_parts, images = [], []
        for part in content:
            if not isinstance(part, dict):
                continue
            if part.get("type") == "text":
                text_parts.append(str(part.get("text", "")))
            elif part.get("type") == "image_url":
                image_url = part.get("image_url", {})
                url = image_url.get("url", "") if isinstance(image_url, dict) else ""
                if isinstance(url, str) and "base64," in url:
                    images.append(url.split("base64,", 1)[1])
        entry = {"role": item.get("role", "user"), "content": "\\n".join(text_parts) or "Analyze the attached image."}
        if images:
            entry["images"] = images[:4]
        converted.append(entry)
    return converted


def _apply_language_policy(messages: list[dict[str, Any]]) -> None:
    """Keep every model response in the language used by the latest user request."""
    latest_user = next(
        (
            _message_text(item.get("content", ""))
            for item in reversed(messages)
            if item.get("role") == "user"
        ),
        "",
    )
    if not latest_user:
        return
    policy = (
        "Always answer in the same language as the user's latest request. "
        "If the user writes in Serbian (Latin or Cyrillic), respond in Serbian; "
        "otherwise use the language the user used. Keep product names, code, "
        "API identifiers and technical terms unchanged where appropriate. "
        "Do not switch to English merely because system instructions are in English."
    )
    system = next((item for item in messages if item.get("role") == "system"), None)
    if system is None:
        messages.insert(0, {"role": "system", "content": policy})
    elif policy not in str(system.get("content", "")):
        system["content"] = str(system.get("content", "")) + "\n" + policy


def _options(model: str, temperature: float, max_tokens: int) -> dict[str, Any]:
    # Qwen 2.5 3B is the local CPU Horizon fallback; a modestly warmer
    # temperature helps synthesis while keeping the 2K context footprint small.
    effective_temperature = max(temperature, 0.45) if model == "Nexus 1 Horizon" else temperature
    return {
        "temperature": effective_temperature,
        "num_predict": max_tokens,
        "num_ctx": MODEL_CONTEXT.get(model, 4096),
    }


def _requested_arithmetic_expression(messages: list[dict[str, Any]]) -> str | None:
    """Extract a simple explicit arithmetic request for deterministic calculator execution."""
    user_text = "\n".join(
        _message_text(item.get("content", ""))
        for item in messages
        if item.get("role") == "user"
    )
    if not re.search(r"\b(izracunaj|izračunaj|calculate|compute|koliko\s+je|what\s+is)\b", user_text, re.I):
        return None
    number = r"(?:\d+(?:\.\d+)?|\.\d+)"
    expression = rf"{number}(?:\s*(?:\*\*|[+\-*/^])\s*{number})+"
    match = re.search(expression, user_text)
    return match.group(0).strip() if match else None


async def _inject_calculator_result(messages: list[dict[str, Any]]) -> str | None:
    expression = _requested_arithmetic_expression(messages)
    if expression is None:
        return None
    result = await execute_tool("safe_calculator", {"expression": expression})
    system = next((item for item in messages if item.get("role") == "system"), None)
    note = (
        "\n\n[SAFE CALCULATOR VERIFIED RESULT] "
        f"{expression} = {result.get('result')}. "
        "Use this exact computed value in the answer and explain the operation."
    )
    if system is not None:
        system["content"] = str(system.get("content", "")) + note
    else:
        messages.insert(0, {"role": "system", "content": note.strip()})
    return expression


def _tool_calls(message: dict[str, Any]) -> list[dict[str, Any]]:
    calls = message.get("tool_calls", [])
    return (
        [
            call
            for call in calls
            if isinstance(call, dict) and isinstance(call.get("function"), dict)
        ]
        if isinstance(calls, list)
        else []
    )


async def _complete_with_tools(
    messages: list[dict[str, Any]],
    local_model: str,
    model: str,
    temperature: float,
    max_tokens: int,
) -> tuple[str, dict[str, int], list[str]]:
    base, _ = _config()
    usage = {"prompt_tokens": 0, "completion_tokens": 0}
    tool_events: list[str] = []
    working = [dict(item) for item in messages]
    _apply_language_policy(working)
    if working and working[0].get("role") == "system":
        working[0]["content"] += (
            "\nUse Nexus Tools whenever public web research, URL content, exact arithmetic or dataset statistics materially improve the answer. Cite source URLs."
        )
    calculator_expression = await _inject_calculator_result(working)
    if calculator_expression:
        tool_events.append("SAFE CALCULATOR")
    try:
        async with httpx.AsyncClient(timeout=float(os.getenv('MODEL_GATEWAY_TIMEOUT', '180')), headers=_upstream_headers()) as client:
            for _ in range(5):
                response = await client.post(
                    f"{base}/api/chat",
                    json={
                        "model": local_model,
                        "messages": _ollama_messages(working),
                        "tools": TOOL_DEFINITIONS,
                        "stream": False,
                        "keep_alive": "5m",
                        "options": _options(model, temperature, max_tokens),
                    },
                )
                response.raise_for_status()
                payload = response.json()
                usage["prompt_tokens"] += int(payload.get("prompt_eval_count", 0))
                usage["completion_tokens"] += int(payload.get("eval_count", 0))
                message = payload.get("message", {})
                calls = _tool_calls(message)
                if not calls:
                    content = message.get("content")
                    if not isinstance(content, str):
                        raise HTTPException(
                            status_code=502, detail="Model returned an invalid response"
                        )
                    return content, usage, tool_events
                working.append(
                    {
                        "role": "assistant",
                        "content": message.get("content", ""),
                        "tool_calls": calls,
                    }
                )
                for call in calls:
                    fn = call["function"]
                    name = str(fn.get("name", ""))
                    arguments = fn.get("arguments", {})
                    if not isinstance(arguments, dict):
                        arguments = {}
                    tool_events.append(TOOL_LABELS.get(name, "TOOL"))
                    result = await execute_tool(name, arguments)
                    working.append(
                        {
                            "role": "tool",
                            "tool_name": name,
                            "content": json.dumps(result, ensure_ascii=False)[:14000],
                        }
                    )
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=503, detail="Self-hosted model runtime unavailable"
        ) from exc
    raise HTTPException(status_code=502, detail="Model exceeded the maximum tool-call rounds")


async def _stream_once(
    messages: list[dict[str, Any]],
    local_model: str,
    model: str,
    temperature: float,
    max_tokens: int,
    stats: dict[str, Any],
) -> AsyncIterator[str]:
    base, _ = _config()
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(float(os.getenv('MODEL_GATEWAY_TIMEOUT', '180')), connect=10), headers=_upstream_headers()) as client:
            async with client.stream(
                "POST",
                f"{base}/api/chat",
                json={
                    "model": local_model,
                    "messages": _ollama_messages(messages),
                    "tools": TOOL_DEFINITIONS,
                    "stream": True,
                    "keep_alive": "5m",
                    "options": _options(model, temperature, max_tokens),
                },
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line.strip():
                        continue
                    try:
                        item = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    message = item.get("message", {})
                    piece = message.get("content")
                    if isinstance(piece, str) and piece:
                        yield piece
                    calls = _tool_calls(message)
                    if calls:
                        stats["tool_calls"] = calls
                    stats["prompt_tokens"] = int(
                        item.get("prompt_eval_count", stats.get("prompt_tokens", 0))
                    )
                    stats["completion_tokens"] = int(
                        item.get("eval_count", stats.get("completion_tokens", 0))
                    )
                    if item.get("done"):
                        stats["done"] = True
    except httpx.HTTPError as exc:
        stats["error"] = "Self-hosted model runtime unavailable"
        raise HTTPException(
            status_code=503, detail="Self-hosted model runtime unavailable"
        ) from exc


def _chunk(
    identifier: str,
    created: int,
    model: str,
    delta: dict[str, Any],
    finish: str | None = None,
    extra: dict[str, Any] | None = None,
) -> str:
    choice: dict[str, Any] = {"index": 0, "delta": delta, "finish_reason": finish}
    item: dict[str, Any] = {
        "id": identifier,
        "object": "chat.completion.chunk",
        "created": created,
        "model": model,
        "choices": [choice],
    }
    if extra:
        item.update(extra)
    return "data: " + json.dumps(item, ensure_ascii=False) + "\n\n"


async def _stream_response(
    payload: ChatRequest, model: str, local_model: str
) -> AsyncIterator[str]:
    identifier = f"chatcmpl-{uuid.uuid4().hex}"
    created = int(time.time())
    messages = [item.model_dump() for item in payload.messages]
    if not any(item["role"] == "system" for item in messages):
        messages.insert(
            0,
            {
                "role": "system",
                "content": "You are a helpful BLACK NEXUS assistant. Use available Nexus Tools when they materially improve accuracy. Cite source URLs when using web search or URL fetch. For Vector and Horizon, provide a brief high-level rationale summary and verification checks only; never reveal hidden chain-of-thought.",
            },
        )
    messages[0]["content"] += (
        "\nUse Nexus Tools whenever public web research, URL content, exact arithmetic or dataset statistics materially improve the answer. Cite source URLs. For Vector and Horizon, provide a concise high-level rationale summary and verification checks only; never reveal hidden chain-of-thought."
    )
    _apply_language_policy(messages)
    calculator_expression = await _inject_calculator_result(messages)
    stats: dict[str, Any] = {}
    yield _chunk(identifier, created, model, {"role": "assistant"})
    if calculator_expression:
        yield _chunk(identifier, created, model, {"content": "\n[TOOL: SAFE CALCULATOR]\n"})
    async for piece in _stream_once(
        messages, local_model, model, payload.temperature, payload.max_tokens, stats
    ):
        yield _chunk(identifier, created, model, {"content": piece})
    calls = stats.get("tool_calls", [])
    total_prompt = int(stats.get("prompt_tokens", 0))
    total_completion = int(stats.get("completion_tokens", 0))
    rounds = 0
    while calls and rounds < 4:
        rounds += 1
        messages.append({"role": "assistant", "content": "", "tool_calls": calls})
        for call in calls:
            fn = call["function"]
            name = str(fn.get("name", ""))
            arguments = fn.get("arguments", {})
            if not isinstance(arguments, dict):
                arguments = {}
            label = TOOL_LABELS.get(name, "TOOL")
            yield _chunk(identifier, created, model, {"content": f"\n[TOOL: {label}]\n"})
            result = await execute_tool(name, arguments)
            messages.append(
                {
                    "role": "tool",
                    "tool_name": name,
                    "content": json.dumps(result, ensure_ascii=False)[:14000],
                }
            )
        stats = {}
        async for piece in _stream_once(
            messages, local_model, model, payload.temperature, payload.max_tokens, stats
        ):
            yield _chunk(identifier, created, model, {"content": piece})
        total_prompt += int(stats.get("prompt_tokens", 0))
        total_completion += int(stats.get("completion_tokens", 0))
        calls = stats.get("tool_calls", [])
    if calls:
        yield _chunk(
            identifier,
            created,
            model,
            {"content": "\nTool execution stopped after the safety limit."},
        )
    yield _chunk(
        identifier,
        created,
        model,
        {},
        "stop",
        {
            "usage": {
                "prompt_tokens": total_prompt,
                "completion_tokens": total_completion,
                "total_tokens": total_prompt + total_completion,
            }
        },
    )
    yield "data: [DONE]\n\n"


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "black-nexus-gateway"}


@app.get("/ready")
async def ready() -> dict[str, str]:
    base, _ = _config()
    try:
        async with httpx.AsyncClient(timeout=3, headers=_upstream_headers()) as client:
            response = await client.get(f"{base}/api/tags")
            response.raise_for_status()
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=503, detail="Self-hosted model runtime unavailable"
        ) from exc
    return {"status": "ready", "provider": "ollama"}



@app.post("/v1/embeddings")
async def embeddings(payload: dict[str, Any]) -> dict[str, Any]:
    base, _ = _config()
    model = str(payload.get("model") or "nomic-embed-text:latest")
    input_value = payload.get("input", "")
    if not isinstance(input_value, (str, list)):
        raise HTTPException(status_code=400, detail="Embedding input must be text or a list of text")
    try:
        async with httpx.AsyncClient(timeout=90, headers=_upstream_headers()) as client:
            response = await client.post(f"{base}/api/embed", json={"model": model, "input": input_value})
            response.raise_for_status()
        vectors = response.json().get("embeddings", [])
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail="Self-hosted embedding runtime unavailable") from exc
    if not isinstance(vectors, list) or not vectors:
        raise HTTPException(status_code=502, detail="Embedding model returned no vectors")
    return {"object": "list", "model": model, "data": [{"object": "embedding", "index": i, "embedding": vector} for i, vector in enumerate(vectors)]}


@app.get("/v1/models")
async def models() -> dict[str, Any]:
    base, default = _config()
    try:
        async with httpx.AsyncClient(timeout=8, headers=_upstream_headers()) as client:
            response = await client.get(f"{base}/api/tags")
            response.raise_for_status()
        items = response.json().get("models", [])
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=503, detail="Self-hosted model runtime unavailable"
        ) from exc
    available = {item.get("name") for item in items if isinstance(item, dict)}
    data = [
        {"id": brand, "object": "model", "owned_by": "black-nexus"}
        for brand, local in MODEL_ALIASES.items()
        if local in available
    ]
    return {"object": "list", "default": default, "data": data}


@app.post("/v1/chat/completions")
async def chat(payload: ChatRequest) -> Any:
    base, default = _config()
    model = payload.model or default
    local_model = _resolve_model(model)
    if model not in MODEL_ALIASES:
        raise HTTPException(status_code=400, detail="Unsupported NEXUS model")
    if payload.stream:
        return StreamingResponse(
            _stream_response(payload, model, local_model),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )
    content, usage, tool_events = await _complete_with_tools(
        [item.model_dump() for item in payload.messages],
        local_model,
        model,
        payload.temperature,
        payload.max_tokens,
    )
    if tool_events:
        content = "".join(f"[TOOL: {label}]\n" for label in tool_events) + content
    return {
        "id": f"chatcmpl-{uuid.uuid4().hex}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": model,
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": content},
                "finish_reason": "stop",
            }
        ],
        "usage": {**usage, "total_tokens": usage["prompt_tokens"] + usage["completion_tokens"]},
        "tool_events": tool_events,
    }
