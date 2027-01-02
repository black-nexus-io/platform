"""Private OpenAI-compatible facade for the self-hosted Ollama runtime."""

from __future__ import annotations

import asyncio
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


# One resident Q4 model prevents expensive model swaps on 8 GB machines.
MODEL_ALIASES = {
    "Nexus 1 Pulse": "gemma3:4b",
    "Nexus 1 Vector": "gemma3:4b",
    "Nexus 1 Horizon": "gemma3:4b",
}
MODEL_CONTEXT = {"Nexus 1 Pulse": 3072, "Nexus 1 Vector": 4096, "Nexus 1 Horizon": 4096}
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


def _is_bhs_request(messages: list[dict[str, Any]]) -> bool:
    latest = next((_message_text(item.get("content", "")) for item in reversed(messages) if item.get("role") == "user"), "")
    if re.search(r"[\u010d\u0107\u017e\u0161\u0111\u010c\u0106\u017d\u0160\u0110]", latest):
        return True
    return re.search(
        r"\b(ja|ti|mi|vi|sta|kako|zasto|zelim|moze|molim|uradi|napravi|objasni|koliko|dodaj|ukloni|sredi|treba|hocu|necu|da li|moj|moja|moje|ovaj|ova|ovo|sistem|radi|greska)\b",
        latest,
        re.IGNORECASE,
    ) is not None

def _is_code_request(messages: list[dict[str, Any]] | None) -> bool:
    if not messages:
        return False
    latest = next(
        (_message_text(item.get("content", "")) for item in reversed(messages) if item.get("role") == "user"),
        "",
    )
    if not latest:
        return False
    if "```" in latest:
        return True
    return re.search(
        r"\b(typescript|javascript|python|sql|react|next\.js|html|css|docker|powershell|bash|terminal|"
        r"programir\w*|kodir\w*|skript\w*|funkcij\w*|komponent\w*|debug\w*|refactor\w*|"
        r"compile\w*|stack trace|exception|bug|npm|npx|git|github|vercel|ollama|vulkan|onnx|"
        r"transformers\.js|api endpoint|implement\w*|write code|code review|source code)\b",
        latest,
        re.IGNORECASE,
    ) is not None


def _has_image_payload(messages: list[dict[str, Any]] | None) -> bool:
    if not messages:
        return False
    for item in messages:
        if item.get("role") != "user":
            continue
        content = item.get("content")
        if isinstance(content, list) and any(
            isinstance(part, dict) and part.get("type") == "image_url"
            for part in content
        ):
            return True
    return False


def _resolve_model(model: str, messages: list[dict[str, Any]] | None = None) -> str:
    # Vision turns are pinned to Gemma 3; code routing applies only to text-only turns.
    if _has_image_payload(messages):
        return "gemma3:4b"
    if _is_code_request(messages):
        return os.getenv("OLLAMA_CODE_MODEL", "qwen2.5-coder:3b")
    return MODEL_ALIASES.get(model, "gemma3:4b")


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


def _contains_cjk(text: str) -> bool:
    return re.search(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]", text or "") is not None


def _user_wrote_chinese(messages: list[dict[str, Any]]) -> bool:
    latest = next((_message_text(item.get("content", "")) for item in reversed(messages) if item.get("role") == "user"), "")
    return _contains_cjk(latest)


def _append_user_language_instruction(messages: list[dict[str, Any]], language: str) -> None:
    user = next((item for item in reversed(messages) if item.get("role") == "user"), None)
    if user is None:
        return
    instruction = (
        "OBAVEZNO: Ceo odgovor, svi naslovi, objašnjenja, liste i eventualni kratki sažetak pristupa napiši isključivo na srpskom jeziku (latinica). Ne koristi kineske znakove niti prelazi na engleski."
        if language == "Serbian (Latin)" else
        "OBAVEZNO: Ceo odgovor i svi naslovi napiši isključivo na srpskom jeziku (ćirilica). Ne koristi kineske znakove niti prelazi na engleski."
        if language == "Serbian (Cyrillic)" else
        f"MANDATORY: Write the entire response, headings and lists only in {language}. Do not use Chinese characters unless the user explicitly requested Chinese."
    )
    content = user.get("content", "")
    if isinstance(content, str) and instruction not in content:
        user["content"] = content.rstrip() + "\n\n" + instruction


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
    if _contains_cjk(latest_user):
        language = "Chinese"
    elif re.search(r"[\u0400-\u04ff]", latest_user):
        language = "Serbian (Cyrillic)" if re.search(r"[\u0452\u0458\u0459\u045a\u045b\u045f\u0402\u0408\u0409\u040a\u040b\u040f]", latest_user) else "Russian"
    elif re.search(r"[\u010d\u0107\u017e\u0161\u0111\u010c\u0106\u017d\u0160\u0110]", latest_user) or re.search(r"\b(šta|sta|sam|smo|su|testirao|testirala|želim|zelim|tačno|tacno|kako|zašto|zasto|može|moze|molim|uradi|napravi|objasni|koliko|dodaj|ukloni|sredi)\b", latest_user, re.I):
        language = "Serbian (Latin)"
    else:
        language = "the user's language"
    _append_user_language_instruction(messages, language)
    policy = (
        "Always answer in the same language as the user's latest request. "
        "If the user writes in Serbian (Latin or Cyrillic), respond in Serbian; "
        "otherwise use the language the user used. Keep product names, code, "
        "API identifiers and technical terms unchanged where appropriate. "
        "Do not switch to English merely because system instructions are in English. "
        "Use the same language for the entire response, including headings, explanations and lists. "
        "Reference glossary: RAG means Retrieval-Augmented Generation (retrieval of relevant external or private information followed by generation grounded in that context). "
        "Never invent an alternative expansion for RAG. "
        "Address every explicit sub-question, requested explanation and numbered requirement in the user's message; do not stop after the first calculation or answer only the easiest part. "
        "When responding in Serbian, use natural, idiomatic, grammatically correct Serbian with correct cases, gender and agreement. "
        "Avoid literal translations and awkward constructions. Do not repeat the same sentence, claim or paragraph; state each point once and move forward. "
        "Prefer concise, natural Serbian phrasing with correct grammatical cases, gender and number agreement."
    )
    system = next((item for item in messages if item.get("role") == "system"), None)
    if system is None:
        messages.insert(0, {"role": "system", "content": policy})
    elif policy not in str(system.get("content", "")):
        system["content"] = str(system.get("content", "")) + "\n" + policy


def _options(model: str, temperature: float, max_tokens: int) -> dict[str, Any]:
    # Modes tune generation only; the loaded model and KV context stay stable.
    mode_defaults = {
        "Nexus 1 Pulse": (0.25, 256),
        "Nexus 1 Vector": (0.35, 768),
        "Nexus 1 Horizon": (0.45, 1024),
    }
    default_temperature, default_tokens = mode_defaults.get(model, (0.35, 512))
    return {
        "temperature": min(default_temperature, max(0.0, temperature)),
        "num_predict": min(max_tokens, default_tokens) if max_tokens > 0 else default_tokens,
        "num_ctx": MODEL_CONTEXT.get(model, 4096),
        "repeat_penalty": 1.12,
    }


def _requested_arithmetic_expression(messages: list[dict[str, Any]]) -> str | None:
    """Detect explicit arithmetic, including expression-only prompts, for deterministic calculation."""
    user_text = "\n".join(
        _message_text(item.get("content", ""))
        for item in messages
        if item.get("role") == "user"
    ).strip()
    number = r"(?:\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:,\d+)?|\d+(?:\.\d+)?|\.\d+)"
    expression = rf"[+-]?{number}(?:\s*(?:\*\*|[+\-*/^])\s*[+-]?{number})+"
    command = re.search(r"\b(?:izracunaj|izračunaj|calculate|compute|koliko\s+je|what\s+is)\b\s*[:=]?\s*", user_text, re.I)
    if command:
        candidate = user_text[command.end():]
        match = re.search(expression, candidate)
        return match.group(0).strip() if match else None
    # Without a command word, only calculate when the entire user message is an expression.
    match = re.fullmatch(rf"\s*({expression})\s*[?!.]?\s*", user_text)
    return match.group(1).strip() if match else None


async def _inject_calculator_result(messages: list[dict[str, Any]]) -> str | None:
    expression = _requested_arithmetic_expression(messages)
    if expression is None:
        return None
    result = await execute_tool("safe_calculator", {"expression": expression})
    if "error" in result:
        raise HTTPException(status_code=400, detail=f"Safe Calculator rejected the expression: {result['error']}")
    system = next((item for item in messages if item.get("role") == "system"), None)
    note = (
        "\n\n[SAFE CALCULATOR VERIFIED RESULT] "
        f"{expression} = {result.get('result')}. "
        "Use this exact computed value in the answer and explain the operation. "
        "Still answer every other question, requested explanation and numbered item in the user's message; the calculation must not replace or shorten the rest of the response."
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
    timeout_seconds: float | None = None,
) -> tuple[str, dict[str, int], list[str]]:
    base, _ = _config()
    usage = {"prompt_tokens": 0, "completion_tokens": 0}
    tool_events: list[str] = []
    working = [dict(item) for item in messages]
    language_retry_used = False
    _apply_language_policy(working)
    if working and working[0].get("role") == "system":
        working[0]["content"] += (
            "\nUse Nexus Tools whenever public web research, URL content, exact arithmetic or dataset statistics materially improve the answer. Cite source URLs."
        )
    calculator_expression = await _inject_calculator_result(working)
    if calculator_expression:
        tool_events.append("SAFE CALCULATOR")
    try:
        request_timeout = timeout_seconds or float(os.getenv("MODEL_GATEWAY_TIMEOUT", "180"))
        async with httpx.AsyncClient(timeout=request_timeout, headers=_upstream_headers()) as client:
            for _ in range(5):
                response = await client.post(
                    f"{base}/api/chat",
                    json={
                        "model": local_model,
                        "messages": _ollama_messages(working),
                        "tools": TOOL_DEFINITIONS,
                        "stream": False,
                        "keep_alive": -1,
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
                    if not content.strip():
                        raise HTTPException(status_code=502, detail="Model returned an empty response")
                    if _contains_cjk(content) and not _user_wrote_chinese(working):
                        if language_retry_used:
                            raise HTTPException(status_code=502, detail="Model returned text in the wrong writing system after language retry")
                        language_retry_used = True
                        original_user = _message_text(next((item for item in reversed(working) if item.get("role") == "user"), {}).get("content", ""))
                        retry_language = "Serbian (Cyrillic)" if re.search(r"[\u0400-\u04ff]", original_user) else "Serbian (Latin)"
                        _append_user_language_instruction(working, retry_language)
                        working.append({"role": "system", "content": "LANGUAGE VALIDATION FAILED: the previous draft contained CJK characters. Discard it completely and regenerate the full answer in the user's language only. Do not include CJK characters."})
                        continue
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
                    label = TOOL_LABELS.get(name, "TOOL")
                    if label not in tool_events:
                        tool_events.append(label)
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


async def _complete_with_fallback(
    messages: list[dict[str, Any]],
    local_model: str,
    model: str,
    temperature: float,
    max_tokens: int,
) -> tuple[str, dict[str, int], list[str]]:
    """Retry a failed generation once on the same resident Gemma model."""
    primary_error: Exception | None = None
    try:
        result = await _complete_with_tools(
            messages, local_model, model, temperature, max_tokens,
            timeout_seconds=float(os.getenv("MODEL_GATEWAY_PRIMARY_TIMEOUT", "45")),
        )
        if result[0].strip():
            return result
    except (HTTPException, httpx.HTTPError, TimeoutError, ValueError, KeyError, TypeError) as exc:
        primary_error = exc
    print(f"[model-gateway] active model {model!r} failed; making one quiet retry: {primary_error}")
    try:
        retry = await _complete_with_tools(
            messages, local_model, model, temperature, max_tokens,
            timeout_seconds=float(os.getenv("MODEL_GATEWAY_PRIMARY_RETRY_TIMEOUT", "90")),
        )
        if retry[0].strip():
            return retry
    except (HTTPException, httpx.HTTPError, TimeoutError, ValueError, KeyError, TypeError) as exc:
        print(f"[model-gateway] active model retry failed: {exc}")
    print(f"[model-gateway] single resident Gemma runtime failed after retry: {primary_error}")
    latest_user = next((_message_text(item.get("content", "")) for item in reversed(messages) if item.get("role") == "user"), "")
    failure = "Generisanje nije uspelo ni nakon automatskih pokušaja. Zahtev nije završen." if re.search(r"[čćžšđČĆŽŠĐ]|\b(sam|smo|su|testirao|testirala|šta|sta|kako|objasni|uradi)\b", latest_user, re.I) else "I couldn't generate a complete answer on this attempt. Please retry; the request was not completed."
    return (failure, {"prompt_tokens": 0, "completion_tokens": 0}, [])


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
                    "keep_alive": -1,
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
    """Stream local Ollama tokens immediately; bound the first-token wait."""
    identifier = f"chatcmpl-{uuid.uuid4().hex}"
    created = int(time.time())
    messages = [item.model_dump() for item in payload.messages]
    if not any(item["role"] == "system" for item in messages):
        messages.insert(0, {
            "role": "system",
            "content": "You are a helpful BLACK NEXUS assistant. Use available Nexus Tools when they materially improve accuracy. Cite source URLs. Never reveal hidden chain-of-thought.",
        })
    _apply_language_policy(messages)
    system = next((item for item in messages if item.get("role") == "system"), None)
    if system:
        system["content"] += "\nUse Nexus Tools when web research, URL content, exact arithmetic or dataset statistics materially improve accuracy. Cite source URLs."

    stats: dict[str, Any] = {"prompt_tokens": 0, "completion_tokens": 0, "tool_calls": [], "tool_events": []}
    stream = _stream_once(
        messages, local_model, model, payload.temperature, payload.max_tokens, stats
    )
    answer_parts: list[str] = []
    answer_streamed = False
    yield _chunk(identifier, created, model, {"role": "assistant"})
    try:
        try:
            first_piece = await asyncio.wait_for(
                anext(stream), timeout=float(os.getenv("MODEL_GATEWAY_FIRST_TOKEN_TIMEOUT", "15"))
            )
        except StopAsyncIteration:
            first_piece = ""
        if first_piece:
            answer_parts.append(first_piece)
            yield _chunk(identifier, created, model, {"content": first_piece})
            answer_streamed = True
        async for piece in stream:
            if piece:
                answer_parts.append(piece)
                yield _chunk(identifier, created, model, {"content": piece})
                answer_streamed = True
    except asyncio.TimeoutError:
        await stream.aclose()
        print("[model-gateway] first-token watchdog fired; switching to one bounded direct completion")
        try:
            content, usage, tool_events = await _complete_with_tools(
                messages, local_model, model, payload.temperature, payload.max_tokens,
                timeout_seconds=float(os.getenv("MODEL_GATEWAY_WATCHDOG_FALLBACK_TIMEOUT", "35")),
            )
            answer_parts = [content]
            stats["prompt_tokens"] = usage["prompt_tokens"]
            stats["completion_tokens"] = usage["completion_tokens"]
            stats["tool_events"] = tool_events
        except (HTTPException, httpx.HTTPError, TimeoutError, ValueError, KeyError, TypeError) as exc:
            print(f"[model-gateway] bounded direct completion failed: {exc}")
            answer_parts = ["NEXUS could not reach the local model runtime. Check the Ollama tunnel and retry."]
    except (HTTPException, httpx.HTTPError, ValueError, TypeError) as exc:
        await stream.aclose()
        if answer_streamed:
            print(f"[model-gateway] stream interrupted after first token: {exc}")
            yield _chunk(
                identifier, created, model,
                {"content": "\\n\\nThe response stream was interrupted. Please retry."},
            )
            answer_parts = []
        else:
            print(f"[model-gateway] live stream failed; attempting one bounded direct completion: {exc}")
            try:
                content, usage, tool_events = await _complete_with_tools(
                    messages, local_model, model, payload.temperature, payload.max_tokens,
                    timeout_seconds=float(os.getenv("MODEL_GATEWAY_WATCHDOG_FALLBACK_TIMEOUT", "35")),
                )
                answer_parts = [content]
                stats["prompt_tokens"] = usage["prompt_tokens"]
                stats["completion_tokens"] = usage["completion_tokens"]
                stats["tool_events"] = tool_events
            except (HTTPException, httpx.HTTPError, TimeoutError, ValueError, KeyError, TypeError):
                answer_parts = ["NEXUS could not reach the local model runtime. Check the Ollama tunnel and retry."]

    if stats.get("tool_calls") and not answer_streamed:
        try:
            content, usage, tool_events = await _complete_with_tools(
                messages, local_model, model, payload.temperature, payload.max_tokens,
                timeout_seconds=float(os.getenv("MODEL_GATEWAY_TOOL_TIMEOUT", "45")),
            )
            answer_parts = [content]
            stats["prompt_tokens"] = usage["prompt_tokens"]
            stats["completion_tokens"] = usage["completion_tokens"]
            stats["tool_events"] = tool_events
        except (HTTPException, httpx.HTTPError, TimeoutError, ValueError, KeyError, TypeError) as exc:
            print(f"[model-gateway] tool completion failed: {exc}")
            if not answer_parts:
                answer_parts = ["The requested tool operation could not be completed. Please retry."]

    for label in dict.fromkeys(stats.get("tool_events", [])):
        yield _chunk(identifier, created, model, {"content": f"\n[TOOL: {label}]\n"})
    if not answer_parts:
        answer_parts = ["The local model returned an empty response. Please retry."]
    if not stats.get("completion_tokens"):
        stats["completion_tokens"] = max(1, sum(len(part.split()) for part in answer_parts))
    if not answer_streamed:
        for part in answer_parts:
            if part:
                yield _chunk(identifier, created, model, {"content": part})
    prompt_tokens = int(stats.get("prompt_tokens", 0))
    completion_tokens = int(stats.get("completion_tokens", 0))
    yield _chunk(
        identifier, created, model, {}, "stop",
        {"usage": {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
        }},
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
            response = await client.post(f"{base}/api/embed", json={"model": model, "input": input_value, "keep_alive": "30s"})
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
    messages = [item.model_dump() for item in payload.messages]
    local_model = _resolve_model(model, messages)
    if model not in MODEL_ALIASES:
        raise HTTPException(status_code=400, detail="Unsupported NEXUS model")
    if payload.stream:
        return StreamingResponse(
            _stream_response(payload, model, local_model),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )
    try:
        content, usage, tool_events = await _complete_with_tools(
            messages,
            local_model,
            model,
            payload.temperature,
            payload.max_tokens,
            timeout_seconds=float(os.getenv("MODEL_GATEWAY_DIRECT_TIMEOUT", "35")),
        )
    except (HTTPException, httpx.HTTPError, TimeoutError, ValueError, KeyError, TypeError) as exc:
        raise HTTPException(
            status_code=503,
            detail="The local model did not respond within the direct-completion limit. Check the Ollama tunnel and retry.",
        ) from exc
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
