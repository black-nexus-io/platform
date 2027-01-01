"""Private, tenant-isolated document knowledge base and source-grounded retrieval."""
from __future__ import annotations

import hashlib
import uuid
from typing import Annotated, Any

import httpx
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.auth import TenantAccess, get_tenant_access, require_writer
from app.db import get_db

router = APIRouter(prefix="/api/v1/knowledge", tags=["knowledge-base"])
MAX_UPLOAD_BYTES = 12 * 1024 * 1024
ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".py", ".sql", ".csv"}


class SearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=6000)
    limit: int = Field(default=6, ge=1, le=12)


class TrainingApproval(BaseModel):
    approved: bool


async def _embed_many(values: list[str]) -> list[str]:
    import os
    base = os.getenv("MODEL_GATEWAY_URL", "").rstrip("/")
    token = os.getenv("MODEL_GATEWAY_API_KEY", "")
    if not base or not token:
        raise HTTPException(status_code=503, detail="Embedding gateway is not configured")
    try:
        async with httpx.AsyncClient(timeout=120, headers={"Authorization": f"Bearer {token}"}) as client:
            response = await client.post(
                f"{base}/v1/embeddings",
                json={"model": os.getenv("NEXUS_EMBEDDING_MODEL", "nomic-embed-text:latest"), "input": values},
            )
            response.raise_for_status()
            rows = response.json().get("data", [])
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail="Knowledge embedding runtime is unavailable") from exc
    vectors = [row.get("embedding") for row in rows if isinstance(row, dict)]
    if len(vectors) != len(values) or any(not isinstance(v, list) or len(v) != 768 for v in vectors):
        raise HTTPException(status_code=502, detail="Embedding model returned an invalid vector batch")
    return ["[" + ",".join(f"{float(x):.8f}" for x in vector) + "]" for vector in vectors]


def _extract_text(filename: str, content: bytes) -> tuple[str, list[tuple[int | None, str]]]:
    suffix = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    if suffix == "pdf":
        from io import BytesIO
        from pypdf import PdfReader
        reader = PdfReader(BytesIO(content))
        pages = [(index + 1, (page.extract_text() or "").strip()) for index, page in enumerate(reader.pages)]
        return "\n\n".join(text for _, text in pages if text), pages
    if suffix == "docx":
        from io import BytesIO
        from docx import Document
        document = Document(BytesIO(content))
        value = "\n".join(p.text for p in document.paragraphs if p.text.strip())
    else:
        try:
            value = content.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise HTTPException(status_code=400, detail="Only UTF-8 text documents are supported") from exc
    value = value.replace("\x00", "").strip()
    if not value:
        raise HTTPException(status_code=400, detail="No extractable text found in this document")
    return value, [(None, value)]


def _chunks(pages: list[tuple[int | None, str]], size: int = 1400, overlap: int = 180) -> list[tuple[int | None, str]]:
    result: list[tuple[int | None, str]] = []
    for page, value in pages:
        clean = " ".join(value.split())
        start = 0
        while start < len(clean):
            end = min(len(clean), start + size)
            if end < len(clean):
                boundary = clean.rfind(" ", start + size // 2, end)
                if boundary > start:
                    end = boundary
            piece = clean[start:end].strip()
            if len(piece) >= 40:
                result.append((page, piece))
            if end >= len(clean):
                break
            start = max(start + 1, end - overlap)
    return result[:3000]


def _document(row: Any) -> dict[str, Any]:
    return {
        "id": str(row["id"]), "title": row["title"], "filename": row["filename"],
        "mime_type": row["mime_type"], "byte_size": row["byte_size"],
        "domain_slug": row["domain_slug"], "jurisdiction": row["jurisdiction"],
        "source_reference": row["source_reference"], "license_attested": row["license_attested"],
        "verified_for_training": row["verified_for_training"], "status": row["status"],
        "created_at": row["created_at"].isoformat() if row["created_at"] else None,
    }


@router.get("/domain-packs")
def list_domain_packs(
    access: Annotated[TenantAccess, Depends(get_tenant_access)],
    db: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    rows = db.execute(text("""
        SELECT p.slug,p.name,p.description,
          COALESCE(json_agg(json_build_object('title',s.title,'publisher',s.publisher,'url',s.url,
            'jurisdiction',s.jurisdiction,'verification_status',s.verification_status)
            ORDER BY s.title) FILTER (WHERE s.id IS NOT NULL),'[]'::json) AS sources
        FROM nexus_domain_packs p LEFT JOIN nexus_domain_sources s ON s.pack_id=p.id
        GROUP BY p.id ORDER BY p.name
    """)).mappings().all()
    return [dict(row) for row in rows]


@router.get("/documents")
def list_documents(
    access: Annotated[TenantAccess, Depends(get_tenant_access)],
    db: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    rows = db.execute(text("""
        SELECT id,title,filename,mime_type,byte_size,domain_slug,jurisdiction,source_reference,
          license_attested,verified_for_training,status,created_at
        FROM nexus_knowledge_documents WHERE tenant_id=:tenant AND user_id=:user
        ORDER BY created_at DESC
    """), {"tenant": access.tenant_id, "user": access.user_id}).mappings().all()
    return [_document(row) for row in rows]


@router.post("/documents", status_code=status.HTTP_201_CREATED)
async def upload_document(
    access: Annotated[TenantAccess, Depends(get_tenant_access)],
    db: Annotated[Session, Depends(get_db)],
    file: Annotated[UploadFile, File(...)],
    domain_slug: Annotated[str, Form()] = "everyday",
    jurisdiction: Annotated[str, Form()] = "International / not jurisdiction-specific",
    source_reference: Annotated[str, Form()] = "",
    license_attested: Annotated[bool, Form()] = False,
) -> dict[str, Any]:
    require_writer(access)
    if not license_attested:
        raise HTTPException(status_code=400, detail="Confirm that you have the right to upload and process this document")
    if not jurisdiction.strip() or len(jurisdiction) > 120 or len(source_reference) > 1000:
        raise HTTPException(status_code=400, detail="Provide a valid jurisdiction and source reference")
    pack_exists = db.execute(text("SELECT 1 FROM nexus_domain_packs WHERE slug=:slug"),
                              {"slug": domain_slug}).scalar_one_or_none()
    if not pack_exists:
        raise HTTPException(status_code=400, detail="Unknown Domain Knowledge Pack")
    filename = (file.filename or "source.txt").replace("\\", "/").split("/")[-1][:240]
    suffix = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if suffix not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=415, detail="Supported formats: PDF, DOCX, TXT, MD, PY, SQL and CSV")
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if not content or len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File must be between 1 byte and 12 MB")
    extracted, pages = _extract_text(filename, content)
    chunks = _chunks(pages)
    if not chunks:
        raise HTTPException(status_code=400, detail="Document contains no usable text chunks")
    embeddings: list[str] = []
    for start in range(0, len(chunks), 24):
        embeddings.extend(await _embed_many([chunk for _, chunk in chunks[start:start + 24]]))
    digest = hashlib.sha256(content).hexdigest()
    existing = db.execute(text("""
        SELECT id,title,filename,mime_type,byte_size,domain_slug,jurisdiction,source_reference,
          license_attested,verified_for_training,status,created_at
        FROM nexus_knowledge_documents WHERE tenant_id=:tenant AND user_id=:user AND sha256=:sha
    """), {"tenant": access.tenant_id, "user": access.user_id, "sha": digest}).mappings().one_or_none()
    if existing:
        return _document(existing)
    document_id = uuid.uuid4()
    mime = file.content_type or "application/octet-stream"
    db.execute(text("""
        INSERT INTO nexus_knowledge_documents
        (id,tenant_id,user_id,title,filename,mime_type,sha256,byte_size,domain_slug,jurisdiction,
         source_reference,license_attested,original_content,extracted_text,status)
        VALUES (:id,:tenant,:user,:title,:filename,:mime,:sha,:size,:domain,:jurisdiction,
         :source_reference,:license_attested,:raw,:extracted,'indexed')
    """), {"id": document_id, "tenant": access.tenant_id, "user": access.user_id,
           "title": filename.rsplit(".", 1)[0][:240], "filename": filename, "mime": mime,
           "sha": digest, "size": len(content), "domain": domain_slug, "jurisdiction": jurisdiction.strip(),
           "source_reference": source_reference.strip() or None, "license_attested": license_attested,
           "raw": content, "extracted": extracted})
    for index, ((page, chunk), embedding) in enumerate(zip(chunks, embeddings, strict=True)):
        db.execute(text("""
            INSERT INTO nexus_knowledge_chunks
            (id,document_id,tenant_id,user_id,chunk_index,page_number,content,embedding)
            VALUES (:id,:document,:tenant,:user,:index,:page,:content,CAST(:embedding AS vector))
        """), {"id": uuid.uuid4(), "document": document_id, "tenant": access.tenant_id,
               "user": access.user_id, "index": index, "page": page, "content": chunk,
               "embedding": embedding})
    db.commit()
    row = db.execute(text("""
        SELECT id,title,filename,mime_type,byte_size,domain_slug,jurisdiction,source_reference,
          license_attested,verified_for_training,status,created_at
        FROM nexus_knowledge_documents WHERE id=:id
    """), {"id": document_id}).mappings().one()
    return _document(row) | {"chunk_count": len(chunks)}


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: uuid.UUID,
    access: Annotated[TenantAccess, Depends(get_tenant_access)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    require_writer(access)
    deleted = db.execute(text("""
        DELETE FROM nexus_knowledge_documents WHERE id=:id AND tenant_id=:tenant AND user_id=:user RETURNING id
    """), {"id": document_id, "tenant": access.tenant_id, "user": access.user_id}).scalar_one_or_none()
    if deleted is None:
        raise HTTPException(status_code=404, detail="Knowledge document not found")
    db.commit()
    return Response(status_code=204)


@router.put("/documents/{document_id}/training-approval")
def set_training_approval(
    document_id: uuid.UUID,
    payload: TrainingApproval,
    access: Annotated[TenantAccess, Depends(get_tenant_access)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    require_writer(access)
    if payload.approved:
        enabled = db.execute(text("""
            SELECT enabled FROM nexus_training_preferences WHERE tenant_id=:tenant AND user_id=:user
        """), {"tenant": access.tenant_id, "user": access.user_id}).scalar_one_or_none()
        if not enabled:
            raise HTTPException(status_code=403, detail="Enable Training Data Vault opt-in before approving training sources")
        source = db.execute(text("""
            SELECT license_attested,jurisdiction FROM nexus_knowledge_documents
            WHERE id=:id AND tenant_id=:tenant AND user_id=:user
        """), {"id": document_id, "tenant": access.tenant_id, "user": access.user_id}).mappings().one_or_none()
        if source is None:
            raise HTTPException(status_code=404, detail="Knowledge document not found")
        if not source["license_attested"] or not source["jurisdiction"]:
            raise HTTPException(status_code=400, detail="Source rights and jurisdiction metadata are required")
    row = db.execute(text("""
        UPDATE nexus_knowledge_documents SET verified_for_training=:approved,updated_at=now()
        WHERE id=:id AND tenant_id=:tenant AND user_id=:user
        RETURNING id,verified_for_training
    """), {"id": document_id, "tenant": access.tenant_id, "user": access.user_id,
           "approved": payload.approved}).mappings().one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Knowledge document not found")
    db.commit()
    return {"id": str(row["id"]), "verified_for_training": row["verified_for_training"]}


@router.post("/search")
async def search_knowledge(
    payload: SearchRequest,
    access: Annotated[TenantAccess, Depends(get_tenant_access)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    embedding = (await _embed_many([payload.query]))[0]
    rows = db.execute(text("""
        SELECT c.id,c.content,c.page_number,d.title,d.filename,d.domain_slug,d.jurisdiction,
          d.source_reference,d.verified_for_training,
          1-(c.embedding <=> CAST(:embedding AS vector)) AS similarity
        FROM nexus_knowledge_chunks c
        JOIN nexus_knowledge_documents d ON d.id=c.document_id
        WHERE c.tenant_id=:tenant AND c.user_id=:user
        ORDER BY c.embedding <=> CAST(:embedding AS vector)
        LIMIT :limit
    """), {"embedding": embedding, "tenant": access.tenant_id, "user": access.user_id,
           "limit": payload.limit}).mappings().all()
    results = []
    for row in rows:
        results.append({
            "chunk_id": str(row["id"]), "title": row["title"], "filename": row["filename"],
            "page": row["page_number"], "similarity": round(float(row["similarity"]), 4),
            "domain_slug": row["domain_slug"], "jurisdiction": row["jurisdiction"],
            "source_reference": row["source_reference"],
            "verified_for_training": row["verified_for_training"], "content": row["content"],
            "citation": f"{row['filename']}" + (f", p. {row['page_number']}" if row["page_number"] else "") + f" ({row['jurisdiction']})",
        })
    return {"query": payload.query, "results": results}


@router.get("/training-export.jsonl")
def export_verified_knowledge(
    access: Annotated[TenantAccess, Depends(get_tenant_access)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    enabled = db.execute(text("""
        SELECT enabled FROM nexus_training_preferences WHERE tenant_id=:tenant AND user_id=:user
    """), {"tenant": access.tenant_id, "user": access.user_id}).scalar_one_or_none()
    if not enabled:
        raise HTTPException(status_code=403, detail="Training export requires explicit Training Data Vault opt-in")
    rows = db.execute(text("""
        SELECT d.filename,d.sha256,d.domain_slug,d.jurisdiction,d.source_reference,d.license_attested,
          c.content,c.page_number,c.chunk_index
        FROM nexus_knowledge_chunks c
        JOIN nexus_knowledge_documents d ON d.id=c.document_id
        WHERE c.tenant_id=:tenant AND c.user_id=:user AND d.verified_for_training=true
        ORDER BY d.filename,c.chunk_index
    """), {"tenant": access.tenant_id, "user": access.user_id}).mappings().all()
    lines = []
    for row in rows:
        lines.append(__import__("json").dumps({
            "text": row["content"],
            "metadata": {"kind": "verified_source", "source": row["filename"], "sha256": row["sha256"],
                         "page": row["page_number"], "domain_slug": row["domain_slug"],
                         "jurisdiction": row["jurisdiction"], "source_reference": row["source_reference"],
                         "license_attested": row["license_attested"], "verified": True, "training_opt_in": True},
        }, ensure_ascii=False))
    examples = db.execute(text("""
        SELECT kind,prompt,chosen,rejected,source,created_at FROM nexus_training_examples
        WHERE tenant_id=:tenant AND user_id=:user ORDER BY created_at
    """), {"tenant": access.tenant_id, "user": access.user_id}).mappings().all()
    for row in examples:
        item = ({"prompt": row["prompt"], "chosen": row["chosen"], "rejected": row["rejected"]}
                if row["kind"] == "dpo" else
                {"messages": [{"role": "user", "content": row["prompt"]},
                              {"role": "assistant", "content": row["chosen"]}]})
        item["metadata"] = {"kind": row["kind"], "source": row["source"],
                            "training_opt_in": True, "created_at": row["created_at"].isoformat()}
        lines.append(__import__("json").dumps(item, ensure_ascii=False))
    body = "\n".join(lines) + ("\n" if lines else "")
    return Response(content=body, media_type="application/x-ndjson",
                    headers={"Content-Disposition": 'attachment; filename="black-nexus-verified-training.jsonl"'})


async def retrieve_knowledge_context(db: Session, access: TenantAccess, query: str, limit: int = 6) -> str:
    """Retrieve private chunks and relevant official-source directory links for the user's profession."""
    if not query.strip():
        return ""
    profession_row = db.execute(text("""
        SELECT content FROM nexus_memory_items
        WHERE tenant_id=:tenant AND user_id=:user AND category='profession'
        ORDER BY updated_at DESC LIMIT 1
    """), {"tenant": access.tenant_id, "user": access.user_id}).scalar_one_or_none()
    domain_query = (query + " " + str(profession_row or "")).lower()
    domain_patterns = {
        "law": ("law", "legal", "lawyer", "advokat", "pravo", "sud", "regulation", "contract"),
        "medicine": ("medical", "medicine", "health", "doctor", "medicina", "lekar", "clinical", "patient"),
        "construction": ("construction", "architecture", "building", "građev", "arhitekt", "structural", "site"),
        "finance": ("finance", "economic", "account", "tax", "finans", "ekonom", "porez", "bank"),
        "education": ("education", "science", "research", "school", "obraz", "nauka", "student", "teacher"),
        "business": ("business", "trade", "commerce", "retail", "biznis", "trgov", "company", "sales"),
        "crafts-logistics": ("craft", "logistics", "transport", "electrician", "zanat", "logistik", "električar"),
        "creative": ("creative", "design", "copyright", "media", "dizajn", "kreativ", "artist"),
        "engineering": ("engineering", "software", "cyber", "developer", "inženjer", "program", "network"),
        "everyday": ("everyday", "consumer", "public service", "life", "svakodnev", "potrošač"),
    }
    matched_slug = next((slug for slug, words in domain_patterns.items() if any(word in domain_query for word in words)), None)
    directory_context = ""
    if matched_slug:
        sources = db.execute(text("""
            SELECT s.title,s.publisher,s.url,s.jurisdiction
            FROM nexus_domain_sources s JOIN nexus_domain_packs p ON p.id=s.pack_id
            WHERE p.slug=:slug ORDER BY s.title LIMIT 6
        """), {"slug": matched_slug}).mappings().all()
        if sources:
            directory_context = (
                "[OFFICIAL SOURCE DIRECTORY — POINTERS ONLY; source text has not been ingested. "
                "Use Nexus web research to open/check the current source before relying on it.\n"
                + "\n".join(f"- {s['title']} ({s['publisher']}, {s['jurisdiction']}): {s['url']}" for s in sources)
                + "\n]"
            )
    count = db.execute(text("SELECT 1 FROM nexus_knowledge_documents WHERE tenant_id=:tenant AND user_id=:user LIMIT 1"),
                       {"tenant": access.tenant_id, "user": access.user_id}).scalar_one_or_none()
    if count is None:
        return directory_context
    embedding = (await _embed_many([query[:6000]]))[0]
    rows = db.execute(text("""
        SELECT c.content,c.page_number,d.filename,d.domain_slug,d.jurisdiction,d.source_reference,
          1-(c.embedding <=> CAST(:embedding AS vector)) AS similarity
        FROM nexus_knowledge_chunks c JOIN nexus_knowledge_documents d ON d.id=c.document_id
        WHERE c.tenant_id=:tenant AND c.user_id=:user
        ORDER BY c.embedding <=> CAST(:embedding AS vector) LIMIT :limit
    """), {"embedding": embedding, "tenant": access.tenant_id, "user": access.user_id,
           "limit": max(1, min(limit, 10))}).mappings().all()
    relevant = [row for row in rows if float(row["similarity"]) >= 0.18]
    private_context = "\n\n".join(
        f"[PRIVATE SOURCE: {row['filename']}" + (f", page {row['page_number']}" if row["page_number"] else "") +
        f", domain {row['domain_slug']}, jurisdiction {row['jurisdiction']}" +
        (f", reference {row['source_reference']}" if row["source_reference"] else "") + "]\n" + str(row["content"])
        for row in relevant
    )
    return "\n\n".join(part for part in (private_context, directory_context) if part)
