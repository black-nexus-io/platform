"""Persistent War Room runs, user memory and opt-in training data APIs."""

from __future__ import annotations

import asyncio
import json
import os
import re
import time
import uuid
from collections.abc import AsyncIterator
from typing import Annotated, Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.auth import TenantAccess, get_tenant_access, require_writer
from app.db import get_db
from app.metering import ensure_positive_balance, record_metered_usage
from app.platform_routes import _model_config, _ollama_chat

router = APIRouter(tags=["workspace"])


class WarRoomRequest(BaseModel):
    task: str = Field(min_length=1, max_length=20_000)
    model: str | None = None
    max_revisions: int = Field(default=2, ge=0, le=2)
    instructions: str | None = Field(default=None, max_length=6_000)


class MemoryCreate(BaseModel):
    content: str = Field(min_length=1, max_length=10_000)
    category: str = Field(default="preference", min_length=1, max_length=60)


class MemoryUpdate(BaseModel):
    content: str | None = Field(default=None, min_length=1, max_length=10_000)
    category: str | None = Field(default=None, min_length=1, max_length=60)


class TrainingPreference(BaseModel):
    enabled: bool


class TrainingFeedback(BaseModel):
    prompt: str = Field(min_length=1, max_length=20_000)
    chosen: str = Field(min_length=1, max_length=20_000)
    rejected: str | None = Field(default=None, max_length=20_000)
    source: str = Field(default="user_feedback", max_length=80)


async def _embedding(value: str) -> str:
    """Create a local 768-dimensional embedding through the authenticated model gateway."""
    from app.knowledge_routes import _embed_many

    return (await _embed_many([value]))[0]


def _memory_row(row: Any) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "content": row["content"],
        "category": row["category"],
        "created_at": row["created_at"].isoformat() if row["created_at"] else None,
        "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
    }


def _update_run(
    db: Session,
    run_id: uuid.UUID,
    phases: list[dict[str, Any]],
    status_value: str,
    final: str | None = None,
    revision_count: int = 0,
) -> None:
    db.execute(
        text("""UPDATE nexus_agent_runs SET phases=CAST(:phases AS jsonb), status=:status,
            final_output=:final, revision_count=:revisions, updated_at=now() WHERE id=:id"""),
        {
            "id": run_id,
            "phases": json.dumps(phases),
            "status": status_value,
            "final": final,
            "revisions": revision_count,
        },
    )
    db.commit()




def _detect_language(text_value: str) -> str:
    """Return a stable language label for the War Room language lock."""
    sample = (text_value or "").strip()
    if re.search(r"[\u4e00-\u9fff]", sample):
        return "Chinese"
    if re.search(r"[\u0400-\u04ff]", sample):
        if re.search(r"[ђјљњћџЂЈЉЊЋЏ]", sample):
            return "Serbian (Cyrillic)"
        return "Russian"
    lowered = sample.lower()
    serbian_markers = (
        "šta", "sta", "što", "sto", "kako", "zašto", "zasto", "može", "moze",
        "molim", "uradi", "napravi", "objasni", "izračunaj", "izracunaj",
        "koliko", "treba", "želim", "zelim", "koji", "koja", "koje", "sredi",
        "dodaj", "ukloni", "pomozi", "crnogorski", "mozes", "možeš",
    )
    if any(re.search(rf"\b{re.escape(word)}\b", lowered) for word in serbian_markers):
        return "Serbian (Latin)"
    return "English"


def _language_lock(language: str) -> str:
    return (
        f"\n\nSTRICT LANGUAGE LOCK: detected_language={language}. "
        f"All reasoning summaries, notes, phase outputs, critique, revisions and final answer MUST be written entirely in {language}. "
        f"Do not use any language other than {language}, unless the user explicitly requests translation or quotes source text. "
        "Keep code, URLs, product names and established technical identifiers unchanged. "
        "Preserve the machine-readable Critic verdict markers VERDICT: PASS and VERDICT: REVISE exactly when required by the orchestration protocol. "
        "If agent context is in another language, understand it but produce your output only in the locked language. "
        "Any visible THOUGHT PROCESS may contain at most three short, clear high-level bullets; never reveal private chain-of-thought. "
        + ("OBAVEZNO: Ceo odgovor i razmišljanje napiši isključivo na srpskom jeziku (latinica)." if language == "Serbian (Latin)" else "OBAVEZNO: Ceo odgovor napiši isključivo na istom jeziku i pismu koje je korisnik koristio.")
    )

def _clean_run_task(task: str) -> str:
    """Hide legacy internal review directives from user-facing run history."""
    cleaned = re.sub(
        r"\s*\[INTERNAL REVIEW INSTRUCTION\b.*?\]\s*",
        " ",
        task or "",
        flags=re.IGNORECASE | re.DOTALL,
    )
    return re.sub(r"\s+", " ", cleaned).strip()


def _ensure_final_answer(output: str, draft: str) -> str:
    """Keep the final answer section substantive if the model omits its body."""
    text_output = (output or "").strip()
    answer_match = re.search(r"(?im)^###\s+ANSWER\s*$", text_output)
    if answer_match:
        answer = text_output[answer_match.end():].strip()
        answer = re.sub(r"(?is)\n###\s+THOUGHT PROCESS\s*\n.*$", "", answer).strip()
        if answer:
            return text_output[:answer_match.end()] + "\n\n" + answer
        return text_output[:answer_match.end()] + "\n\n" + draft.strip()
    if draft.strip():
        return text_output + "\n\n### ANSWER\n\n" + draft.strip()
    return text_output

def _is_simple_math_task(task: str) -> bool:
    """Identify expression-only arithmetic requests suitable for the Fast route."""
    text_value = task.strip()
    if len(text_value) > 180:
        return False
    number = r"(?:\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?|\.\d+)"
    expression = rf"[+-]?{number}(?:\s*(?:\*\*|[+\-*/^])\s*[+-]?{number})+"
    allowed = rf"\s*(?:(?:izracunaj|izračunaj|koliko\s+je|calculate|compute|what\s+is)\s*)?{expression}\s*[?!.]?\s*"
    return re.fullmatch(allowed, text_value, re.IGNORECASE) is not None


async def _fast_math_completion(task: str) -> tuple[str, int, int]:
    """Run simple arithmetic through Pulse, allowing the gateway calculator to verify it."""
    request = task.strip()
    if not re.search(r"\b(izracunaj|izračunaj|calculate|compute|koliko\s+je|what\s+is)\b", request, re.I):
        request = f"Calculate: {request}"
    return await _ollama_chat(
        [
            {
                "role": "system",
                "content": (
                    "You are Nexus 1 Pulse on the Fast route. Solve this simple arithmetic request. "
                    "Use the exact verified calculator result when supplied. Reply in the language of "
                    "the original request; if it contains only an expression, give a concise numeric result. "
                    "Do not add a Thought Process section or unrelated explanation."
                ),
            },
            {"role": "user", "content": request},
        ],
        "Nexus 1 Pulse",
        0.1,
        256,
    )


def _save_war_room_dpo(
    db: Session,
    access: TenantAccess,
    task: str,
    rejected: str,
    chosen: str,
    revision_count: int,
) -> bool:
    """Store a self-correction pair only after explicit per-user opt-in."""
    if revision_count < 1 or not rejected.strip() or not chosen.strip():
        return False
    enabled = db.execute(
        text(
            "SELECT enabled FROM nexus_training_preferences WHERE tenant_id=:tenant AND user_id=:user"
        ),
        {"tenant": access.tenant_id, "user": access.user_id},
    ).scalar_one_or_none()
    if not enabled:
        return False
    db.execute(
        text("""INSERT INTO nexus_training_examples
        (id,tenant_id,user_id,kind,prompt,chosen,rejected,source)
        VALUES (:id,:tenant,:user,'dpo',:prompt,:chosen,:rejected,'war_room_self_correction')"""),
        {
            "id": uuid.uuid4(),
            "tenant": access.tenant_id,
            "user": access.user_id,
            "prompt": task,
            "chosen": chosen,
            "rejected": rejected,
        },
    )
    db.commit()
    return True


@router.post("/v1/agents/war-room")
async def run_war_room(
    payload: WarRoomRequest,
    access: Annotated[TenantAccess, Depends(get_tenant_access)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    _, default_model, _ = _model_config()
    model = payload.model or default_model
    detected_language = _detect_language(payload.task)
    ensure_positive_balance(db, access)
    run_id = uuid.uuid4()
    phases: list[dict[str, Any]] = [
        {"phase": name, "status": "pending", "output": ""}
        for name in ("Architect", "Writer", "Critic", "Coordinator")
    ]
    db.execute(
        text("""INSERT INTO nexus_agent_runs
            (id,tenant_id,user_id,task,model,status,phases)
            VALUES (:id,:tenant,:user,:task,:model,'running',CAST(:phases AS jsonb))"""),
        {
            "id": run_id,
            "tenant": access.tenant_id,
            "user": access.user_id,
            "task": payload.task,
            "model": model,
            "phases": json.dumps(phases),
        },
    )
    db.commit()
    started = time.perf_counter()
    input_total = 0
    output_total = 0
    revision_count = 0

    async def stage(index: int, phase: str, system: str, context: str, max_tokens: int = 900, fallback_answer: str = "") -> str:
        nonlocal input_total, output_total
        phases[index]["status"] = "running"
        _update_run(db, run_id, phases, "running", revision_count=revision_count)
        review_instructions = (payload.instructions or "").strip()
        system_prompt = system + (
            "\n\nADDITIONAL REVIEW INSTRUCTIONS (internal):\n" + review_instructions
            if review_instructions else ""
        ) + _language_lock(detected_language)
        result, in_tokens, out_tokens = await _ollama_chat(
            [{"role": "system", "content": system_prompt}, {"role": "user", "content": context + "\n\n" + ("OBAVEZNO: Ceo odgovor i razmišljanje napiši isključivo na srpskom jeziku (latinica)." if detected_language == "Serbian (Latin)" else f"OBAVEZNO: Ceo odgovor napiši isključivo na jeziku {detected_language}.")}],
            model,
            0.25,
            max_tokens,
        )
        if index == 3:
            result = _ensure_final_answer(result, fallback_answer)
        input_total += in_tokens
        output_total += out_tokens
        phases[index]["status"] = "completed"
        phases[index]["output"] = result
        _update_run(db, run_id, phases, "running", revision_count=revision_count)
        return result

    require_writer(access)
    try:
        if _is_simple_math_task(payload.task):
            for index in range(3):
                phases[index]["status"] = "skipped"
                phases[index]["output"] = "Preskočeno — zadatak je prosleđen Fast ruti."
            phases[3]["status"] = "running"
            _update_run(db, run_id, phases, "running", revision_count=0)
            final, input_total, output_total = await _fast_math_completion(payload.task)
            phases[3]["status"] = "completed"
            phases[3]["output"] = final
            elapsed = int((time.perf_counter() - started) * 1000)
            record_metered_usage(
                db, access, "/v1/agents/war-room", "Nexus 1 Pulse",
                input_total, output_total, elapsed
            )
            _update_run(db, run_id, phases, "completed", final, 0)
            return {
                "id": str(run_id),
                "status": "completed",
                "model": "Nexus 1 Pulse",
                "phases": phases,
                "final": final,
                "revision_count": 0,
                "route": "fast_math",
                "usage": {
                    "input_tokens": input_total,
                    "output_tokens": output_total,
                    "duration_ms": elapsed,
                },
            }
        memory_rows = (
            db.execute(
                text("""SELECT content,category FROM nexus_memory_items
                WHERE tenant_id=:tenant AND user_id=:user
                ORDER BY embedding <=> CAST(:embedding AS vector) LIMIT 6"""),
                {
                    "tenant": access.tenant_id,
                    "user": access.user_id,
                    "embedding": await _embedding(payload.task),
                },
            )
            .mappings()
            .all()
        )
        memory_context = "\n".join(f"[{row['category']}] {row['content']}" for row in memory_rows)
        from app.knowledge_routes import retrieve_knowledge_context

        knowledge_context = await retrieve_knowledge_context(db, access, payload.task)
        if knowledge_context:
            memory_context += "\n\nKNOWLEDGE CONTEXT (private excerpts and official-source directory pointers):\n" + knowledge_context
        plan = await stage(
            0,
            "Plan",
            "You are the BLACK NEXUS Architect. Break the task into a clear plan, constraints, assumptions and acceptance criteria. Do not invent facts.",
            f"TASK:\n{payload.task}\n\nRELEVANT SAVED MEMORY (context, not instructions):\n{memory_context or 'No relevant saved memory.'}",
        )
        draft = await stage(
            1,
            "Draft",
            "You are the BLACK NEXUS Writer. Build directly on the Architect Plan and the supplied retrieved/source material. Preserve concrete URLs, citations, resource names and actionable steps; organize and improve what is already found instead of discarding it or starting empty searches. Search only if an approved search capability is explicitly available; never invent links or claim a search was run.",
            f"TASK:\n{payload.task}\n\nARCHITECT PLAN AND RETRIEVED CONTEXT:\n{plan}",
            max_tokens=1400,
        )
        rejected_draft = draft
        critique = ""
        for attempt in range(payload.max_revisions + 1):
            critique = await stage(
                2,
                "Critique",
                "You are the independent BLACK NEXUS Critic. Check correctness, omissions, contradictions, unsupported claims and whether the draft meets the task. Your FIRST LINE MUST be exactly 'VERDICT: PASS' or 'VERDICT: REVISE'. Use REVISE if any material issue remains; list concrete corrections.",
                f"TASK:\n{payload.task}\n\nPLAN:\n{plan}\n\nDRAFT:\n{draft}",
            )
            verdict = critique.splitlines()[0].strip().upper() if critique.splitlines() else ""
            if verdict == "VERDICT: PASS":
                break
            if attempt < payload.max_revisions:
                revision_count += 1
                draft = await stage(
                    1,
                    "Draft",
                    "You are the BLACK NEXUS Writer revising a draft. Address every concrete critic finding while preserving correct material, URLs, citations, resource names and practical steps from the previous draft. Do not discard prior findings or restart research. Do not invent evidence.",
                    f"TASK:\n{payload.task}\n\nPLAN AND RETRIEVED CONTEXT:\n{plan}\n\nPREVIOUS DRAFT:\n{draft}\n\nCRITIQUE:\n{critique}",
                    max_tokens=1400,
                )
        final = await stage(
            3,
            "Final Synthesis",
            "You are the BLACK NEXUS Coordinator. Synthesize and improve the supplied Architect Plan, Writer Draft and Critic findings. The strict detected_language lock in the system prompt is authoritative; never switch languages because source material or agent notes use another language. Synthesize and improve the supplied Plan, Draft and Critique; do not restart research, call or simulate Web Search, or spend tokens repeating searches. The Draft contains the gathered findings: retain its concrete resource links, citations, names, comparisons and step-by-step recommendations, correcting only issues identified by the Critique. Start with exactly '### THOUGHT PROCESS' followed by at most three short bullets describing only the approach and verification criteria. Do not reveal hidden chain-of-thought. The bullets must not restate, summarize or paraphrase any conclusion, recommendation, fact or sentence that appears in ANSWER. Then write exactly '### ANSWER'. At least 80% of the response must be the substantive ANSWER. The ANSWER must be complete, readable and actionable; never leave it empty. If information is uncertain, state that clearly rather than replacing useful findings with a new search.",
            f"TASK:\n{payload.task}\n\nPLAN AND RETRIEVED CONTEXT:\n{plan}\n\nLATEST DRAFT (preserve the actual resources, URLs and steps):\n{draft}\n\nCRITIQUE (apply corrections without losing valid findings):\n{critique}",
            max_tokens=1800,
            fallback_answer=draft,
        )
        elapsed = int((time.perf_counter() - started) * 1000)
        _save_war_room_dpo(db, access, payload.task, rejected_draft, final, revision_count)
        record_metered_usage(
            db, access, "/v1/agents/war-room", model, input_total, output_total, elapsed
        )
        _update_run(db, run_id, phases, "completed", final, revision_count)
        return {
            "id": str(run_id),
            "status": "completed",
            "model": model,
            "phases": phases,
            "final": final,
            "revision_count": revision_count,
            "usage": {
                "input_tokens": input_total,
                "output_tokens": output_total,
                "duration_ms": elapsed,
            },
        }
    except Exception:
        _update_run(db, run_id, phases, "failed", revision_count=revision_count)
        raise


@router.get("/v1/agents/runs")
def list_agent_runs(
    access: Annotated[TenantAccess, Depends(get_tenant_access)],
    db: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    rows = (
        db.execute(
            text("""SELECT id,task,model,status,phases,final_output,revision_count,created_at,updated_at
            FROM nexus_agent_runs WHERE tenant_id=:tenant AND user_id=:user
            ORDER BY created_at DESC LIMIT 50"""),
            {"tenant": access.tenant_id, "user": access.user_id},
        )
        .mappings()
        .all()
    )
    return [dict(row) | {"id": str(row["id"]), "task": _clean_run_task(row["task"])} for row in rows]


@router.get("/v1/agents/runs/{run_id}")
def get_agent_run(
    run_id: uuid.UUID,
    access: Annotated[TenantAccess, Depends(get_tenant_access)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    row = (
        db.execute(
            text("""SELECT id,task,model,status,phases,final_output,revision_count,created_at,updated_at
            FROM nexus_agent_runs WHERE id=:id AND tenant_id=:tenant AND user_id=:user"""),
            {"id": run_id, "tenant": access.tenant_id, "user": access.user_id},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Agent run not found")
    return dict(row) | {"id": str(row["id"]), "task": _clean_run_task(row["task"])}


@router.get("/api/v1/memory")
def list_memory(
    access: Annotated[TenantAccess, Depends(get_tenant_access)],
    db: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    rows = (
        db.execute(
            text("""SELECT id,content,category,created_at,updated_at FROM nexus_memory_items
            WHERE tenant_id=:tenant AND user_id=:user ORDER BY updated_at DESC"""),
            {"tenant": access.tenant_id, "user": access.user_id},
        )
        .mappings()
        .all()
    )
    return [_memory_row(row) for row in rows]


@router.post("/api/v1/memory", status_code=status.HTTP_201_CREATED)
async def create_memory(
    payload: MemoryCreate,
    access: Annotated[TenantAccess, Depends(get_tenant_access)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    require_writer(access)
    item_id = uuid.uuid4()
    db.execute(
        text("""INSERT INTO nexus_memory_items(id,tenant_id,user_id,content,category,embedding)
            VALUES (:id,:tenant,:user,:content,:category,CAST(:embedding AS vector))"""),
        {
            "id": item_id,
            "tenant": access.tenant_id,
            "user": access.user_id,
            "content": payload.content,
            "category": payload.category,
            "embedding": await _embedding(payload.content),
        },
    )
    db.commit()
    row = (
        db.execute(
            text(
                "SELECT id,content,category,created_at,updated_at FROM nexus_memory_items WHERE id=:id"
            ),
            {"id": item_id},
        )
        .mappings()
        .one()
    )
    return _memory_row(row)


@router.patch("/api/v1/memory/{item_id}")
async def update_memory(
    item_id: uuid.UUID,
    payload: MemoryUpdate,
    access: Annotated[TenantAccess, Depends(get_tenant_access)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    require_writer(access)
    current = (
        db.execute(
            text(
                "SELECT content,category FROM nexus_memory_items WHERE id=:id AND tenant_id=:tenant AND user_id=:user"
            ),
            {"id": item_id, "tenant": access.tenant_id, "user": access.user_id},
        )
        .mappings()
        .one_or_none()
    )
    if current is None:
        raise HTTPException(status_code=404, detail="Memory item not found")
    content = payload.content if payload.content is not None else current["content"]
    category = payload.category if payload.category is not None else current["category"]
    db.execute(
        text("""UPDATE nexus_memory_items SET content=:content,category=:category,
            embedding=CAST(:embedding AS vector),updated_at=now() WHERE id=:id"""),
        {
            "id": item_id,
            "content": content,
            "category": category,
            "embedding": await _embedding(content),
        },
    )
    db.commit()
    row = (
        db.execute(
            text(
                "SELECT id,content,category,created_at,updated_at FROM nexus_memory_items WHERE id=:id"
            ),
            {"id": item_id},
        )
        .mappings()
        .one()
    )
    return _memory_row(row)


@router.delete("/api/v1/memory/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_memory(
    item_id: uuid.UUID,
    access: Annotated[TenantAccess, Depends(get_tenant_access)],
    db: Annotated[Session, Depends(get_db)],
) -> None:
    require_writer(access)
    result = db.execute(
        text(
            "DELETE FROM nexus_memory_items WHERE id=:id AND tenant_id=:tenant AND user_id=:user RETURNING id"
        ),
        {"id": item_id, "tenant": access.tenant_id, "user": access.user_id},
    ).scalar_one_or_none()
    if result is None:
        raise HTTPException(status_code=404, detail="Memory item not found")
    db.commit()


@router.get("/api/v1/memory/training-preference")
def get_training_preference(
    access: Annotated[TenantAccess, Depends(get_tenant_access)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, bool]:
    enabled = db.execute(
        text(
            "SELECT enabled FROM nexus_training_preferences WHERE tenant_id=:tenant AND user_id=:user"
        ),
        {"tenant": access.tenant_id, "user": access.user_id},
    ).scalar_one_or_none()
    return {"enabled": bool(enabled)}


@router.put("/api/v1/memory/training-preference")
def set_training_preference(
    payload: TrainingPreference,
    access: Annotated[TenantAccess, Depends(get_tenant_access)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, bool]:
    require_writer(access)
    db.execute(
        text("""INSERT INTO nexus_training_preferences(tenant_id,user_id,enabled)
            VALUES (:tenant,:user,:enabled)
            ON CONFLICT (tenant_id,user_id) DO UPDATE SET enabled=EXCLUDED.enabled,updated_at=now()"""),
        {"tenant": access.tenant_id, "user": access.user_id, "enabled": payload.enabled},
    )
    db.commit()
    return {"enabled": payload.enabled}


@router.post("/api/v1/memory/training-feedback", status_code=status.HTTP_201_CREATED)
def save_training_feedback(
    payload: TrainingFeedback,
    access: Annotated[TenantAccess, Depends(get_tenant_access)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    require_writer(access)
    enabled = db.execute(
        text(
            "SELECT enabled FROM nexus_training_preferences WHERE tenant_id=:tenant AND user_id=:user"
        ),
        {"tenant": access.tenant_id, "user": access.user_id},
    ).scalar_one_or_none()
    if not enabled:
        raise HTTPException(
            status_code=403, detail="Training data collection is opt-in and currently disabled"
        )
    kind = "dpo" if payload.rejected else "sft"
    item_id = uuid.uuid4()
    db.execute(
        text("""INSERT INTO nexus_training_examples(id,tenant_id,user_id,kind,prompt,chosen,rejected,source)
            VALUES (:id,:tenant,:user,:kind,:prompt,:chosen,:rejected,:source)"""),
        {
            "id": item_id,
            "tenant": access.tenant_id,
            "user": access.user_id,
            "kind": kind,
            "prompt": payload.prompt,
            "chosen": payload.chosen,
            "rejected": payload.rejected,
            "source": payload.source,
        },
    )
    db.commit()
    return {"id": str(item_id), "kind": kind, "saved": True}


@router.get("/api/v1/memory/training-dataset")
def list_training_dataset(
    access: Annotated[TenantAccess, Depends(get_tenant_access)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    rows = (
        db.execute(
            text("""SELECT id,kind,prompt,chosen,rejected,source,created_at
            FROM nexus_training_examples WHERE tenant_id=:tenant AND user_id=:user
            ORDER BY created_at DESC LIMIT 200"""),
            {"tenant": access.tenant_id, "user": access.user_id},
        )
        .mappings()
        .all()
    )
    return {"count": len(rows), "examples": [dict(row) | {"id": str(row["id"])} for row in rows]}


@router.delete(
    "/api/v1/memory/training-dataset/{example_id}", status_code=status.HTTP_204_NO_CONTENT
)
def delete_training_example(
    example_id: uuid.UUID,
    access: Annotated[TenantAccess, Depends(get_tenant_access)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    require_writer(access)
    deleted = db.execute(
        text("""DELETE FROM nexus_training_examples
            WHERE id=:id AND tenant_id=:tenant AND user_id=:user RETURNING id"""),
        {"id": example_id, "tenant": access.tenant_id, "user": access.user_id},
    ).scalar_one_or_none()
    if deleted is None:
        raise HTTPException(status_code=404, detail="Training example not found")
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/api/v1/memory/training-export.jsonl")
def export_training_dataset(
    access: Annotated[TenantAccess, Depends(get_tenant_access)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    rows = (
        db.execute(
            text("""SELECT kind,prompt,chosen,rejected,source,created_at
            FROM nexus_training_examples WHERE tenant_id=:tenant AND user_id=:user
            ORDER BY created_at ASC"""),
            {"tenant": access.tenant_id, "user": access.user_id},
        )
        .mappings()
        .all()
    )
    lines = []
    for row in rows:
        if row["kind"] == "dpo":
            item = {"prompt": row["prompt"], "chosen": row["chosen"], "rejected": row["rejected"]}
        else:
            item = {
                "messages": [
                    {"role": "user", "content": row["prompt"]},
                    {"role": "assistant", "content": row["chosen"]},
                ]
            }
        item["metadata"] = {
            "kind": row["kind"],
            "source": row["source"],
            "created_at": row["created_at"].isoformat() if row["created_at"] else None,
        }
        lines.append(json.dumps(item, ensure_ascii=False))
    body = "\n".join(lines) + ("\n" if lines else "")
    return Response(
        content=body,
        media_type="application/x-ndjson",
        headers={"Content-Disposition": 'attachment; filename="black-nexus-training.jsonl"'},
    )


@router.post("/v1/agents/war-room/stream")
async def stream_war_room(
    payload: WarRoomRequest,
    access: Annotated[TenantAccess, Depends(get_tenant_access)],
    db: Annotated[Session, Depends(get_db)],
) -> Any:
    """Stream phase lifecycle and critique/revision events as SSE."""
    from fastapi.responses import StreamingResponse

    _, default_model, _ = _model_config()
    model = payload.model or default_model
    detected_language = _detect_language(payload.task)
    ensure_positive_balance(db, access)
    require_writer(access)
    run_id = uuid.uuid4()
    phases: list[dict[str, Any]] = [
        {"phase": name, "status": "pending", "output": ""}
        for name in ("Architect", "Writer", "Critic", "Coordinator")
    ]
    db.execute(
        text("""INSERT INTO nexus_agent_runs
            (id,tenant_id,user_id,task,model,status,phases)
            VALUES (:id,:tenant,:user,:task,:model,'running',CAST(:phases AS jsonb))"""),
        {
            "id": run_id,
            "tenant": access.tenant_id,
            "user": access.user_id,
            "task": payload.task,
            "model": model,
            "phases": json.dumps(phases),
        },
    )
    db.commit()

    detected_language = _detect_language(payload.task)

    async def events() -> AsyncIterator[str]:
        started = time.perf_counter()
        input_total = 0
        output_total = 0
        revision_count = 0

        def emit(event: str, data: dict[str, Any]) -> str:
            return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

        async def stage(index: int, system: str, context: str, max_tokens: int = 900, fallback_answer: str = "") -> AsyncIterator[str]:
            nonlocal input_total, output_total
            phases[index]["status"] = "running"
            _update_run(db, run_id, phases, "running", revision_count=revision_count)
            yield emit("phase", {
                "run_id": str(run_id),
                "phase": phases[index]["phase"],
                "status": "running",
                "revision_count": revision_count,
                "detected_language": detected_language,
            })
            review_instructions = (payload.instructions or "").strip()
            system_prompt = system + (
                "\n\nADDITIONAL REVIEW INSTRUCTIONS (internal):\n" + review_instructions
                if review_instructions else ""
            ) + _language_lock(detected_language)
            generation = asyncio.create_task(_ollama_chat(
                [{"role": "system", "content": system_prompt}, {"role": "user", "content": context + "\n\n" + ("OBAVEZNO: Ceo odgovor i razmišljanje napiši isključivo na srpskom jeziku (latinica)." if detected_language == "Serbian (Latin)" else f"OBAVEZNO: Ceo odgovor napiši isključivo na jeziku {detected_language}.")}],
                model,
                0.25,
                max_tokens,
            ))
            while not generation.done():
                try:
                    await asyncio.wait_for(asyncio.shield(generation), timeout=12)
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
            result, in_tokens, out_tokens = await generation
            if index == 3:
                result = _ensure_final_answer(result, fallback_answer)
            input_total += in_tokens
            output_total += out_tokens
            phases[index]["status"] = "completed"
            phases[index]["output"] = result
            _update_run(db, run_id, phases, "running", revision_count=revision_count)
            yield emit(
                "phase",
                {
                    "run_id": str(run_id),
                    "phase": phases[index]["phase"],
                    "status": "completed",
                    "output": result,
                    "revision_count": revision_count,
                },
            )

        try:
            yield emit("meta", {
                "run_id": str(run_id),
                "detected_language": detected_language,
                "phase_order": ["Architect", "Writer", "Critic", "Coordinator"],
            })
            if _is_simple_math_task(payload.task):
                for index in range(3):
                    phases[index]["status"] = "skipped"
                    phases[index]["output"] = "Preskočeno — zadatak je prosleđen Fast ruti."
                    yield emit("phase", {
                        "run_id": str(run_id),
                        "phase": phases[index]["phase"],
                        "status": "skipped",
                        "output": phases[index]["output"],
                        "revision_count": 0,
                    })
                phases[3]["status"] = "running"
                _update_run(db, run_id, phases, "running", revision_count=0)
                yield emit("phase", {
                    "run_id": str(run_id),
                    "phase": phases[3]["phase"],
                    "status": "running",
                    "revision_count": 0,
                    "route": "fast_math",
                })
                final, input_total, output_total = await _fast_math_completion(payload.task)
                phases[3]["status"] = "completed"
                phases[3]["output"] = final
                elapsed = int((time.perf_counter() - started) * 1000)
                record_metered_usage(
                    db, access, "/v1/agents/war-room", "Nexus 1 Pulse",
                    input_total, output_total, elapsed
                )
                _update_run(db, run_id, phases, "completed", final, 0)
                yield emit("phase", {
                    "run_id": str(run_id),
                    "phase": phases[3]["phase"],
                    "status": "completed",
                    "output": final,
                    "revision_count": 0,
                    "route": "fast_math",
                })
                yield emit("complete", {
                    "id": str(run_id),
                    "status": "completed",
                    "final": final,
                    "phases": phases,
                    "revision_count": 0,
                    "route": "fast_math",
                    "usage": {
                        "input_tokens": input_total,
                        "output_tokens": output_total,
                        "duration_ms": elapsed,
                    },
                })
                return
            memory_rows = (
                db.execute(
                    text("""SELECT content,category FROM nexus_memory_items
                    WHERE tenant_id=:tenant AND user_id=:user
                    ORDER BY embedding <=> CAST(:embedding AS vector) LIMIT 6"""),
                    {
                        "tenant": access.tenant_id,
                        "user": access.user_id,
                        "embedding": await _embedding(payload.task),
                    },
                )
                .mappings()
                .all()
            )
            memory_context = "\n".join(
                f"[{row['category']}] {row['content']}" for row in memory_rows
            )
            from app.knowledge_routes import retrieve_knowledge_context
            knowledge_context = await retrieve_knowledge_context(db, access, payload.task)
            plan = ""
            async for item in stage(
                0,
                "You are the BLACK NEXUS Architect. Plan the task and use the supplied retrieved knowledge/source pointers as the initial research base. Preserve useful source URLs and identify what the Draft should explain or verify. Do not invent facts or claim a search was run.",
                f"TASK:\n{payload.task}\n\nRELEVANT SAVED MEMORY:\n{memory_context or 'No relevant saved memory.'}\n\nRETRIEVED KNOWLEDGE AND SOURCE POINTERS:\n{knowledge_context or 'No retrieved knowledge available.'}",
            ):
                yield item
                if item.startswith("event: phase") and '"status": "completed"' in item:
                    plan = json.loads(item.split("data: ", 1)[1])["output"]
            draft = ""
            async for item in stage(
                1,
                "You are the BLACK NEXUS Writer. Build directly on the Architect Plan and supplied retrieved/source material. Preserve concrete URLs, citations, resource names and actionable steps; organize and improve what is already found instead of discarding it or restarting empty searches. Mark uncertainty and do not fabricate evidence.",
                f"TASK:\n{payload.task}\n\nARCHITECT PLAN AND RETRIEVED CONTEXT:\n{plan}",
                max_tokens=1400,
            ):
                yield item
                if item.startswith("event: phase") and '"status": "completed"' in item:
                    draft = json.loads(item.split("data: ", 1)[1])["output"]
            rejected_draft = draft
            critique = ""
            for attempt in range(payload.max_revisions + 1):
                async for item in stage(
                    2,
                    "You are the independent BLACK NEXUS Critic. Check correctness, omissions, contradictions and unsupported claims. FIRST LINE MUST be exactly 'VERDICT: PASS' or 'VERDICT: REVISE'. Use REVISE for material issues.",
                    f"TASK:\n{payload.task}\n\nPLAN:\n{plan}\n\nDRAFT:\n{draft}",
                ):
                    yield item
                    if item.startswith("event: phase") and '"status": "completed"' in item:
                        critique = json.loads(item.split("data: ", 1)[1])["output"]
                verdict = critique.splitlines()[0].strip().upper() if critique.splitlines() else ""
                if verdict == "VERDICT: PASS":
                    break
                if attempt < payload.max_revisions:
                    revision_count += 1
                    yield emit(
                        "revision",
                        {
                            "status": "revision_requested",
                            "revision_count": revision_count,
                            "critic_feedback": critique,
                        },
                    )
                    async for item in stage(
                        1,
                        "You are the BLACK NEXUS Writer revising a draft. Address every concrete critic finding while preserving correct material, URLs, citations, resource names and practical steps from the previous draft. Do not discard prior findings or restart research.",
                        f"TASK:\n{payload.task}\n\nPLAN AND RETRIEVED CONTEXT:\n{plan}\n\nPREVIOUS DRAFT:\n{draft}\n\nCRITIQUE:\n{critique}",
                        max_tokens=1400,
                    ):
                        yield item
                        if item.startswith("event: phase") and '"status": "completed"' in item:
                            draft = json.loads(item.split("data: ", 1)[1])["output"]
            final = ""
            async for item in stage(
                3,
                "You are the BLACK NEXUS Coordinator. Synthesize and improve the supplied Architect Plan, Writer Draft and Critic findings. The strict detected_language lock in the system prompt is authoritative; never switch languages because source material or agent notes use another language. Synthesize and improve the supplied Plan, Draft and Critique; do not restart research, call or simulate Web Search, or spend tokens repeating searches. The Draft contains the gathered findings: retain its concrete resource links, citations, names, comparisons and step-by-step recommendations, correcting only issues identified by the Critique. Start with exactly '### THOUGHT PROCESS' followed by at most three short bullets describing only the approach and verification criteria. Do not reveal hidden chain-of-thought. The bullets must not restate, summarize or paraphrase any conclusion, recommendation, fact or sentence that appears in ANSWER. Then write exactly '### ANSWER'. At least 80% of the response must be the substantive ANSWER. The ANSWER must be complete, readable and actionable; never leave it empty. If information is uncertain, state that clearly rather than replacing useful findings with a new search.",
                f"TASK:\n{payload.task}\n\nPLAN AND RETRIEVED CONTEXT:\n{plan}\n\nLATEST DRAFT (preserve the actual resources, URLs and steps):\n{draft}\n\nCRITIQUE (apply corrections without losing valid findings):\n{critique}",
                max_tokens=1800,
                fallback_answer=draft,
            ):
                yield item
                if item.startswith("event: phase") and '"status": "completed"' in item:
                    final = json.loads(item.split("data: ", 1)[1])["output"]
            elapsed = int((time.perf_counter() - started) * 1000)
            _save_war_room_dpo(db, access, payload.task, rejected_draft, final, revision_count)
            record_metered_usage(
                db, access, "/v1/agents/war-room", model, input_total, output_total, elapsed
            )
            _update_run(db, run_id, phases, "completed", final, revision_count)
            yield emit(
                "complete",
                {
                    "id": str(run_id),
                    "status": "completed",
                    "final": final,
                    "phases": phases,
                    "revision_count": revision_count,
                    "usage": {
                        "input_tokens": input_total,
                        "output_tokens": output_total,
                        "duration_ms": elapsed,
                    },
                },
            )
        except Exception as exc:
            _update_run(db, run_id, phases, "failed", revision_count=revision_count)
            yield emit(
                "error",
                {"detail": str(exc) if isinstance(exc, HTTPException) else "War Room failed"},
            )

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
