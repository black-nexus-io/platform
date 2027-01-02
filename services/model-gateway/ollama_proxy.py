from __future__ import annotations
import asyncio, hmac, os
from contextlib import asynccontextmanager
import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse
async def _keep_models_warm() -> None:
    """Refresh every installed Ollama model's residency every four minutes."""
    interval = max(60, int(os.getenv("OLLAMA_KEEPALIVE_INTERVAL", "240")))
    while True:
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(45, connect=5)) as client:
                response = await client.get(f"{BASE}/api/tags")
                response.raise_for_status()
                configured = os.getenv("OLLAMA_KEEPALIVE_MODELS", "gemma3:4b")
                keep_models = {name.strip() for name in configured.split(",") if name.strip()}
                models = response.json().get("models", [])
                for item in models:
                    name = item.get("name") or item.get("model")
                    if not name or name not in keep_models:
                        continue
                    try:
                        await client.post(
                            f"{BASE}/api/generate",
                            json={"model": name, "prompt": " ", "stream": False,
                                  "keep_alive": "5m", "options": {"num_predict": 1}},
                        )
                    except httpx.HTTPError as exc:
                        print(f"[ollama-proxy] keep-alive failed for {name}: {exc}")
        except (httpx.HTTPError, ValueError) as exc:
            print(f"[ollama-proxy] keep-alive discovery failed: {exc}")
        await asyncio.sleep(interval)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    task = asyncio.create_task(_keep_models_warm())
    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


app = FastAPI(docs_url=None, redoc_url=None, lifespan=lifespan)
BASE = os.getenv("OLLAMA_LOCAL_URL", "http://127.0.0.1:11434").rstrip("/")
def authorize(request: Request):
    expected = os.getenv("OLLAMA_PROXY_TOKEN", "")
    supplied = request.headers.get("authorization", "")
    if not expected or not hmac.compare_digest(supplied, f"Bearer {expected}"):
        raise HTTPException(status_code=401, detail="Unauthorized")
@app.get("/health")
async def health(request: Request):
    authorize(request)
    async with httpx.AsyncClient(timeout=3) as client:
        r = await client.get(f"{BASE}/api/tags")
        r.raise_for_status()
        return {"status":"ready"}
@app.get("/api/tags")
async def tags(request: Request):
    authorize(request)
    async with httpx.AsyncClient(timeout=8) as client:
        r = await client.get(f"{BASE}/api/tags")
        r.raise_for_status()
        return r.json()
@app.post("/api/embed")
async def embed(request: Request):
    authorize(request)
    body = await request.json()
    async with httpx.AsyncClient(timeout=90) as client:
        response = await client.post(f"{BASE}/api/embed", json=body)
        response.raise_for_status()
        return response.json()

@app.post("/api/chat")
async def chat(request: Request):
    authorize(request)
    body = await request.json()
    async def stream():
        async with httpx.AsyncClient(timeout=httpx.Timeout(240, connect=10)) as client:
            async with client.stream("POST", f"{BASE}/api/chat", json=body) as r:
                r.raise_for_status()
                async for chunk in r.aiter_bytes():
                    yield chunk
    return StreamingResponse(stream(), media_type="application/x-ndjson")
