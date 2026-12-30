"""Case-wide extraction and evidence-validated analysis pipeline."""

from __future__ import annotations

import hashlib
import os
from typing import Any
from uuid import UUID, uuid4

import httpx
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import (
    ChecklistItem,
    ChecklistTemplate,
    Document,
    DocumentTextBlock,
    DossierFinding,
    DossierReport,
    ProcessingJob,
    ReviewCase,
    Vendor,
)
from app.storage import create_storage_from_env
from services.model_gateway.gateway import AnalysisResult
from services.worker.extract import extract_document


async def process_document(db: Session, *, tenant_id: UUID, document_id: UUID) -> dict[str, Any]:
    """Process every document in the review case so comparisons use complete evidence."""
    target = db.scalar(
        select(Document).where(Document.tenant_id == tenant_id, Document.id == document_id)
    )
    if target is None:
        raise LookupError("Document not found in tenant")
    case = db.scalar(
        select(ReviewCase).where(
            ReviewCase.tenant_id == tenant_id, ReviewCase.id == target.review_case_id
        )
    )
    if case is None:
        raise LookupError("Review case not found")
    documents = list(
        db.scalars(
            select(Document)
            .where(Document.tenant_id == tenant_id, Document.review_case_id == case.id)
            .order_by(Document.created_at)
        )
    )
    storage = create_storage_from_env()
    all_blocks: list[DocumentTextBlock] = []
    try:
        for document in documents:
            document.status = "processing"
            jobs = list(
                db.scalars(
                    select(ProcessingJob).where(
                        ProcessingJob.tenant_id == tenant_id,
                        ProcessingJob.document_id == document.id,
                        ProcessingJob.status.in_(["queued", "failed"]),
                    )
                )
            )
            for job in jobs:
                job.status = "running"
                job.attempts += 1
            content = storage.get(tenant_id=tenant_id, object_key=document.object_key)
            if hashlib.sha256(content).hexdigest() != document.sha256:
                raise ValueError(f"Stored document SHA-256 mismatch: {document.original_filename}")
            existing = list(
                db.scalars(
                    select(DocumentTextBlock)
                    .where(
                        DocumentTextBlock.tenant_id == tenant_id,
                        DocumentTextBlock.document_id == document.id,
                    )
                    .order_by(DocumentTextBlock.ordinal)
                )
            )
            if existing:
                blocks = existing
            else:
                extracted = extract_document(document.original_filename, content)
                blocks = [
                    DocumentTextBlock(
                        id=uuid4(),
                        tenant_id=tenant_id,
                        document_id=document.id,
                        ordinal=block.ordinal,
                        text_content=block.text,
                        source_location=block.source_location,
                        content_sha256=hashlib.sha256(block.text.encode("utf-8")).hexdigest(),
                    )
                    for block in extracted
                ]
                db.add_all(blocks)
                db.flush()
            all_blocks.extend(blocks)
        vendor = db.scalar(
            select(Vendor).where(Vendor.tenant_id == tenant_id, Vendor.id == case.vendor_id)
        )
        templates = list(
            db.scalars(
                select(ChecklistTemplate).where(
                    ChecklistTemplate.tenant_id == tenant_id,
                    ChecklistTemplate.template_key == f"vendor-review:{case.id}",
                    ChecklistTemplate.is_active.is_(True),
                )
            )
        )
        checklist: list[dict[str, Any]] = []
        for template in templates:
            items = list(
                db.scalars(
                    select(ChecklistItem)
                    .where(ChecklistItem.template_id == template.id)
                    .order_by(ChecklistItem.item_key)
                )
            )
            checklist.extend(
                {"key": item.item_key, "label": item.label, "required": item.required}
                for item in items
            )
        doc_by_id = {doc.id: doc for doc in documents}
        evidence = [
            {
                "block_id": str(block.id),
                "document_id": str(block.document_id),
                "filename": doc_by_id[block.document_id].original_filename,
                "text": block.text_content,
            }
            for block in all_blocks
        ]
        gateway_url = os.getenv("MODEL_GATEWAY_URL", "http://127.0.0.1:8001").rstrip("/")
        async with httpx.AsyncClient(timeout=150.0, follow_redirects=False) as client:
            response = await client.post(
                gateway_url + "/v1/analyze",
                json={
                    "vendor": {
                        "legal_name": vendor.legal_name if vendor else "",
                        "registration_number": vendor.registration_number if vendor else None,
                        "category": vendor.category if vendor else None,
                    },
                    "checklist": checklist,
                    "blocks": evidence,
                },
            )
            response.raise_for_status()
            analysis = AnalysisResult.model_validate(response.json())
        latest = db.scalar(
            select(DossierReport)
            .where(DossierReport.tenant_id == tenant_id, DossierReport.review_case_id == case.id)
            .order_by(DossierReport.version.desc())
        )
        if latest is None or latest.status == "approved":
            report = DossierReport(
                id=uuid4(),
                tenant_id=tenant_id,
                review_case_id=case.id,
                version=1 if latest is None else latest.version + 1,
                status="draft",
                executive_summary="Document evidence extracted. All automated findings are pending human review.",
                vendor_profile={},
                assessment={},
            )
            db.add(report)
            db.flush()
        else:
            report = latest
        db.execute(
            delete(DossierFinding).where(
                DossierFinding.tenant_id == tenant_id,
                DossierFinding.report_id == report.id,
                DossierFinding.origin == "model",
                DossierFinding.review_status == "pending",
            )
        )
        block_by_id = {str(block.id): block for block in all_blocks}
        allowed_checklist = {item["key"] for item in checklist}
        verified_facts: list[dict[str, Any]] = []
        persisted = 0
        for fact in analysis.vendor_facts:
            source = block_by_id.get(fact.evidence_block_id)
            if source is None or fact.evidence_quote not in source.text_content:
                continue
            verified_facts.append(
                {
                    "field_key": fact.field_key,
                    "value": fact.value,
                    "evidence_block_id": fact.evidence_block_id,
                    "evidence_quote": fact.evidence_quote,
                    "source_location": source.source_location,
                    "confidence": fact.confidence,
                }
            )
            db.add(
                DossierFinding(
                    id=uuid4(),
                    tenant_id=tenant_id,
                    report_id=report.id,
                    document_id=source.document_id,
                    title=f"Extracted vendor field: {fact.field_key}",
                    severity="informational",
                    description=f"Extracted value: {fact.value}",
                    page_reference=_location_label(source.source_location),
                    source_excerpt=fact.evidence_quote,
                    finding_type="vendor_fact",
                    source_location=source.source_location,
                    source_block_id=source.id,
                    confidence=fact.confidence,
                    origin="model",
                    review_status="pending",
                )
            )
            persisted += 1
        for item in analysis.findings:
            source = block_by_id.get(item.evidence_block_id or "")
            secondary = block_by_id.get(item.secondary_evidence_block_id or "")
            if item.finding_type == "missing_item":
                if item.checklist_item_key not in allowed_checklist:
                    continue
                location = {"kind": "checklist", "item_key": item.checklist_item_key}
                document_ref = None
                page_ref = f"Checklist: {item.checklist_item_key}"
            elif item.finding_type == "contradiction":
                if (
                    source is None
                    or secondary is None
                    or source.id == secondary.id
                    or not item.evidence_quote
                    or not item.secondary_evidence_quote
                    or item.evidence_quote not in source.text_content
                    or item.secondary_evidence_quote not in secondary.text_content
                ):
                    continue
                location = source.source_location
                document_ref = source.document_id
                page_ref = (
                    f"{_location_label(location)}; {_location_label(secondary.source_location)}"
                )
            else:
                if (
                    source is None
                    or not item.evidence_quote
                    or item.evidence_quote not in source.text_content
                ):
                    continue
                location = source.source_location
                document_ref = source.document_id
                page_ref = _location_label(location)
            db.add(
                DossierFinding(
                    id=uuid4(),
                    tenant_id=tenant_id,
                    report_id=report.id,
                    document_id=document_ref,
                    title=item.title,
                    severity=item.severity,
                    description=item.description,
                    page_reference=page_ref,
                    source_excerpt=item.evidence_quote,
                    finding_type=item.finding_type,
                    source_location=location,
                    source_block_id=source.id if source else None,
                    secondary_source_block_id=secondary.id if secondary else None,
                    secondary_source_location=secondary.source_location if secondary else None,
                    secondary_source_excerpt=item.secondary_evidence_quote,
                    confidence=item.confidence,
                    origin="model",
                    review_status="pending",
                )
            )
            persisted += 1
        report.vendor_profile = {
            **(report.vendor_profile or {}),
            "model_extracted_facts": verified_facts,
        }
        for document in documents:
            document.status = "processed"
            jobs = list(
                db.scalars(
                    select(ProcessingJob).where(
                        ProcessingJob.tenant_id == tenant_id,
                        ProcessingJob.document_id == document.id,
                        ProcessingJob.status == "running",
                    )
                )
            )
            for job in jobs:
                job.status = "succeeded"
                job.error_code = None
                job.error_message = None
        case.status = "READY_FOR_REVIEW"
        db.commit()
        return {
            "review_case_id": str(case.id),
            "status": case.status,
            "documents_processed": len(documents),
            "blocks_extracted": len(all_blocks),
            "verified_vendor_facts": len(verified_facts),
            "findings_created": persisted,
            "report_id": str(report.id),
            "human_review_required": True,
        }
    except Exception:
        db.rollback()
        failed = db.scalar(
            select(Document).where(Document.tenant_id == tenant_id, Document.id == document_id)
        )
        if failed is not None:
            failed.status = "failed"
            db.commit()
        raise


def _location_label(location: dict[str, Any]) -> str:
    kind = location.get("kind", "source")
    if "page" in location:
        return f"PDF page {location['page']}"
    if kind == "docx_paragraph":
        return f"DOCX paragraph {location.get('paragraph')}"
    if kind == "docx_table_cell":
        return f"DOCX table {location.get('table')} row {location.get('row')} column {location.get('column')}"
    if kind == "text_line":
        return f"TXT line {location.get('line')}"
    if kind == "csv_cell":
        return f"CSV row {location.get('row')} column {location.get('column')}"
    if kind == "xlsx_cell":
        return f"XLSX {location.get('sheet')}!{location.get('cell')}"
    return str(kind)
