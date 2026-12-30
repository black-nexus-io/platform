"""Private HTTP facade for the self-hosted model gateway."""

from __future__ import annotations

from typing import Any

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from services.model_gateway.gateway import AnalysisResult, LocalModelGateway

app = FastAPI(title="Black Nexus Internal Model Gateway", docs_url=None, redoc_url=None)


class AnalysisRequest(BaseModel):
    vendor: dict[str, Any] = Field(default_factory=dict)
    checklist: list[dict[str, Any]] = Field(default_factory=list, max_length=200)
    blocks: list[dict[str, str]] = Field(default_factory=list, max_length=2000)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ready", "provider": LocalModelGateway().provider}


@app.post("/v1/analyze", response_model=AnalysisResult)
async def analyze(payload: AnalysisRequest) -> AnalysisResult:
    total_chars = sum(len(block.get("text", "")) for block in payload.blocks)
    if total_chars > 500_000:
        raise HTTPException(
            status_code=413, detail="Evidence exceeds the model gateway context limit"
        )
    try:
        return await LocalModelGateway().analyze(
            vendor=payload.vendor, checklist=payload.checklist, blocks=payload.blocks
        )
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=503, detail="Configured self-hosted model is unavailable"
        ) from exc
    except RuntimeError as exc:
        raise HTTPException(
            status_code=502, detail="Model returned invalid structured output"
        ) from exc
