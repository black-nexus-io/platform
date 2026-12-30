"""Private OpenAI-compatible facade for the self-hosted Ollama runtime."""

from __future__ import annotations

import os
import time
import uuid
from typing import Any

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

load_dotenv(override=True)
app = FastAPI(title="BLACK NEXUS Internal Model Gateway", docs_url=None, redoc_url=None)


class Message(BaseModel):
    role: str = Field(pattern="^(system|user|assistant)$")
    content: str = Field(min_length=1, max_length=100_000)


class ChatRequest(BaseModel):
    model: str | None = None
    messages: list[Message] = Field(min_length=1, max_length=100)
    temperature: float = Field(default=0.7, ge=0, le=2)
    max_tokens: int = Field(default=2048, ge=1, le=8192)
    stream: bool = False


MODEL_ALIASES = {
    "Nexus 1 Pulse": "qwen2.5:3b",
    "Nexus 1 Vector": "gemma3:4b",
    "Nexus 1 Horizon": "llama3.1:8b",
}


def _config() -> tuple[str, str]:
    base = os.getenv("MODEL_GATEWAY_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
    default = os.getenv("NEXUS_DEFAULT_MODEL", "Nexus 1 Pulse")
    return base, default


def _resolve_model(model: str) -> str:
    return MODEL_ALIASES.get(model, model)


@app.get("/health")
async def health() -> dict[str, str]:
    base, _ = _config()
    try:
        async with httpx.AsyncClient(timeout=3) as client:
            response = await client.get(f"{base}/api/tags")
            response.raise_for_status()
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=503, detail="Self-hosted model runtime unavailable"
        ) from exc
    return {"status": "ready", "provider": "ollama"}


@app.get("/v1/models")
async def models() -> dict[str, Any]:
    base, default = _config()
    try:
        async with httpx.AsyncClient(timeout=8) as client:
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
async def chat(payload: ChatRequest) -> dict[str, Any]:
    if payload.stream:
        raise HTTPException(status_code=501, detail="Streaming is not enabled in the local gateway")
    base, default = _config()
    model = payload.model or default
    local_model = _resolve_model(model)
    try:
        async with httpx.AsyncClient(timeout=180) as client:
            response = await client.post(
                f"{base}/api/chat",
                json={
                    "model": local_model,
                    "messages": [item.model_dump() for item in payload.messages],
                    "stream": False,
                    "keep_alive": "10m",
                    "options": {
                        "temperature": payload.temperature,
                        "num_predict": payload.max_tokens,
                    },
                },
            )
            response.raise_for_status()
        data = response.json()
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=503, detail="Self-hosted model runtime unavailable"
        ) from exc
    content = data.get("message", {}).get("content")
    if not isinstance(content, str):
        raise HTTPException(status_code=502, detail="Model returned an invalid response")
    prompt_tokens = int(data.get("prompt_eval_count", 0))
    completion_tokens = int(data.get("eval_count", 0))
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
        "usage": {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
        },
    }
