"""Tenant-scoped document extraction and human-review processing endpoints."""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException
from services.worker.pipeline import process_document
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import TenantAccess, get_tenant_access, require_writer
from app.db import get_db
from app.models import Document, DocumentTextBlock, DossierFinding, DossierReport, ReviewCase

router = APIRouter(prefix="/api/v1")
TenantDep = Annotated[TenantAccess, Depends(get_tenant_access)]
DbDep = Annotated[Session, Depends(get_db)]


@router.post("/documents/{document_id}/process")
async def process_document_endpoint(
    document_id: UUID, access: TenantDep, db: DbDep
) -> dict[str, Any]:
    require_writer(access)
    try:
        return await process_document(db, tenant_id=access.tenant_id, document_id=document_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="Document or review case not found") from exc
    except httpx.HTTPStatusError as exc:
        gateway_detail = exc.response.text[:400]
        raise HTTPException(
            status_code=503,
            detail=(
                f"Local model gateway returned HTTP {exc.response.status_code}: {gateway_detail}"
            ),
        ) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Local model gateway connection failed: {type(exc).__name__}",
        ) from exc
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/documents/{document_id}/text-blocks")
def get_document_text_blocks(document_id: UUID, access: TenantDep, db: DbDep) -> dict[str, Any]:
    document = db.scalar(
        select(Document).where(Document.tenant_id == access.tenant_id, Document.id == document_id)
    )
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    blocks = list(
        db.scalars(
            select(DocumentTextBlock)
            .where(
                DocumentTextBlock.tenant_id == access.tenant_id,
                DocumentTextBlock.document_id == document_id,
            )
            .order_by(DocumentTextBlock.ordinal)
        )
    )
    return {
        "document_id": str(document_id),
        "status": document.status,
        "blocks": [
            {
                "id": str(block.id),
                "ordinal": block.ordinal,
                "text": block.text_content,
                "source_location": block.source_location,
                "content_sha256": block.content_sha256,
            }
            for block in blocks
        ],
    }


@router.get("/review-cases/{case_id}/findings")
def list_case_findings(case_id: UUID, access: TenantDep, db: DbDep) -> dict[str, Any]:
    case = db.scalar(
        select(ReviewCase).where(ReviewCase.tenant_id == access.tenant_id, ReviewCase.id == case_id)
    )
    if case is None:
        raise HTTPException(status_code=404, detail="Review case not found")
    reports = select(DossierReport.id).where(
        DossierReport.tenant_id == access.tenant_id, DossierReport.review_case_id == case_id
    )
    findings = list(
        db.scalars(
            select(DossierFinding)
            .where(
                DossierFinding.tenant_id == access.tenant_id, DossierFinding.report_id.in_(reports)
            )
            .order_by(DossierFinding.created_at)
        )
    )
    return {
        "case_id": str(case_id),
        "findings": [
            {
                "id": str(item.id),
                "title": item.title,
                "finding_type": item.finding_type,
                "severity": item.severity,
                "description": item.description,
                "document_id": str(item.document_id) if item.document_id else None,
                "page_reference": item.page_reference,
                "source_excerpt": item.source_excerpt,
                "source_location": item.source_location,
                "source_block_id": str(item.source_block_id) if item.source_block_id else None,
                "secondary_source_location": item.secondary_source_location,
                "secondary_source_block_id": str(item.secondary_source_block_id)
                if item.secondary_source_block_id
                else None,
                "secondary_source_excerpt": item.secondary_source_excerpt,
                "origin": item.origin,
                "confidence": float(item.confidence) if item.confidence is not None else None,
                "review_status": item.review_status,
            }
            for item in findings
        ],
    }
