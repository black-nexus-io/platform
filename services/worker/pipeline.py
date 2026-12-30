"""Case-wide extraction and evidence-validated analysis pipeline."""

from __future__ import annotations

import hashlib
import os
import re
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
from services.model_gateway.gateway import AnalysisResult, ModelFinding
from services.worker.extract import extract_document


def _build_case_findings(
    checklist: list[dict[str, Any]],
    evidence: list[dict[str, str]],
    source_blocks: list[DocumentTextBlock],
) -> list[ModelFinding]:
    """Add deterministic, source-grounded contradictions and checklist gaps."""
    findings: list[ModelFinding] = []

    def first_match(pattern: str) -> list[tuple[re.Match[str], dict[str, str]]]:
        matches: list[tuple[re.Match[str], dict[str, str]]] = []
        compiled = re.compile(pattern, re.IGNORECASE)
        for block in evidence:
            match = compiled.search(block["text"])
            if match:
                matches.append((match, block))
        return matches

    dates = first_match(r"effective date\s*:?\s*(\d{1,2}\s+[A-Za-z]+\s+\d{4}|\d{4}-\d{2}-\d{2})")
    if len(dates) >= 2:
        for (first_match_result, first), (second_match_result, second) in zip(
            dates, dates[1:], strict=False
        ):
            if (
                first["document_id"] != second["document_id"]
                and first_match_result.group(1).casefold()
                != second_match_result.group(1).casefold()
            ):
                findings.append(
                    ModelFinding(
                        finding_type="contradiction",
                        title="Conflicting effective dates",
                        severity="critical",
                        description=(
                            "The same annual cloud hosting agreement has conflicting effective dates: "
                            f"{first_match_result.group(1)} in {first['filename']} and "
                            f"{second_match_result.group(1)} in {second['filename']}."
                        ),
                        evidence_block_id=first["block_id"],
                        evidence_quote=first["text"][:1000],
                        secondary_evidence_block_id=second["block_id"],
                        secondary_evidence_quote=second["text"][:1000],
                        checklist_item_key=None,
                        confidence=1.0,
                    )
                )
                break

    fees = first_match(r"(?:annual recurring service fee|annual fee)\s*:?\s*(?:EUR|€)\s*([\d,]+)")
    if len(fees) >= 2:
        for (first_match_result, first), (second_match_result, second) in zip(
            fees, fees[1:], strict=False
        ):
            first_amount = int(first_match_result.group(1).replace(",", ""))
            second_amount = int(second_match_result.group(1).replace(",", ""))
            if first["document_id"] != second["document_id"] and first_amount != second_amount:
                findings.append(
                    ModelFinding(
                        finding_type="contradiction",
                        title="Conflicting annual service fees",
                        severity="high",
                        description=(
                            "The same annual cloud hosting agreement lists different recurring fees: "
                            f"EUR {first_amount:,} in {first['filename']} and "
                            f"EUR {second_amount:,} in {second['filename']}."
                        ),
                        evidence_block_id=first["block_id"],
                        evidence_quote=first["text"][:1000],
                        secondary_evidence_block_id=second["block_id"],
                        secondary_evidence_quote=second["text"][:1000],
                        checklist_item_key=None,
                        confidence=1.0,
                    )
                )
                break

    evidence_by_id = {block["block_id"]: block for block in evidence}
    negative_iso: dict[str, str] | None = None
    iso_reference_blocks = [
        block for block in source_blocks if "iso 27001" in block.text_content.casefold()
    ]
    for block in source_blocks:
        text = block.text_content.casefold()
        if "not certified" not in text and "no certification" not in text:
            continue
        for reference in iso_reference_blocks:
            same_csv_row = (
                reference.document_id == block.document_id
                and reference.source_location.get("kind") == "csv_cell"
                and block.source_location.get("kind") == "csv_cell"
                and reference.source_location.get("row") == block.source_location.get("row")
            )
            if reference.document_id == block.document_id and (
                same_csv_row or reference.source_location.get("kind") != "csv_cell"
            ):
                negative_iso = evidence_by_id.get(str(block.id))
                if negative_iso:
                    break
        if negative_iso:
            break

    all_text = "\n".join(block["text"] for block in evidence).casefold()
    satisfied = {
        "company_registration": bool(
            re.search(
                r"(?:company\s+)?registration(?:\s+(?:number|no\.?))?\s*[:#]?\s*[a-z0-9-]+",
                all_text,
            )
        ),
        "financial_statements": (
            "financial statements" in all_text
            and any(term in all_text for term in ("audited", "revenue", "operating profit"))
        ),
        "iso_27001": bool(
            "iso 27001" in all_text
            and ("certified" in all_text or "certificate" in all_text)
            and negative_iso is None
        ),
        "cyber_insurance": (
            "cyber liability insurance" in all_text or "cyber insurance" in all_text
        ),
        "dpa_sla": (
            "data processing agreement" in all_text
            or ("service level" in all_text and "availability" in all_text)
        ),
    }

    for item in checklist:
        key = str(item["key"])
        if not item.get("required") or satisfied.get(key, False):
            continue
        source = negative_iso if key == "iso_27001" else None
        findings.append(
            ModelFinding(
                finding_type="missing_item",
                title=f"{item['label']} evidence missing",
                severity="high",
                description=(
                    f"{item['label']} is required but no valid evidence of current compliance "
                    "was found in the uploaded documents."
                ),
                evidence_block_id=source["block_id"] if source else None,
                evidence_quote=source["text"][:1000] if source else None,
                secondary_evidence_block_id=None,
                secondary_evidence_quote=None,
                checklist_item_key=key,
                confidence=1.0,
            )
        )

    return findings


def _executive_summary_draft(
    vendor_name: str,
    document_count: int,
    findings: list[ModelFinding],
) -> str:
    """Create a cautious, evidence-led summary that never decides vendor approval."""
    contradictions = [item for item in findings if item.finding_type == "contradiction"]
    gaps = [item for item in findings if item.finding_type == "missing_item"]
    lines = [
        f"{vendor_name} submitted {document_count} document(s) for vendor due-diligence review.",
        (
            f"The initial evidence review identified {len(contradictions)} cross-document "
            "contradiction(s) and "
            f"{len(gaps)} required evidence gap(s)."
        ),
    ]
    lines.extend(f"- {item.title}: {item.description}" for item in contradictions + gaps)
    lines.append(
        "All automated findings remain pending human review. This draft is not a vendor approval or rejection."
    )
    return "\n".join(lines)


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
        model_analysis_status = "completed"
        model_analysis_error: str | None = None
        try:
            async with httpx.AsyncClient(timeout=60.0, follow_redirects=False) as client:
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
        except (httpx.HTTPError, ValueError, RuntimeError) as exc:
            # Deterministic, source-grounded checks must still complete when local inference is slow.
            analysis = AnalysisResult()
            model_analysis_status = "unavailable"
            model_analysis_error = type(exc).__name__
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
        case_findings = _build_case_findings(checklist, evidence, all_blocks)
        for model_finding in analysis.findings:
            source = block_by_id.get(model_finding.evidence_block_id or "")
            if model_finding.finding_type == "missing_item":
                if model_finding.checklist_item_key not in allowed_checklist:
                    continue
                if any(
                    item.finding_type == "missing_item"
                    and item.checklist_item_key == model_finding.checklist_item_key
                    for item in case_findings
                ):
                    continue
                case_findings.append(model_finding)
                continue
            if model_finding.finding_type == "contradiction":
                secondary = block_by_id.get(model_finding.secondary_evidence_block_id or "")
                if (
                    source is None
                    or secondary is None
                    or source.id == secondary.id
                    or not model_finding.evidence_quote
                    or not model_finding.secondary_evidence_quote
                    or model_finding.evidence_quote not in source.text_content
                    or model_finding.secondary_evidence_quote not in secondary.text_content
                ):
                    continue
                if any(
                    item.finding_type == "contradiction" and item.title == model_finding.title
                    for item in case_findings
                ):
                    continue
                case_findings.append(model_finding)
                continue
            if (
                source is None
                or not model_finding.evidence_quote
                or model_finding.evidence_quote not in source.text_content
            ):
                continue
            case_findings.append(model_finding)
        verified_facts: list[dict[str, Any]] = []
        persisted = 0
        for fact in analysis.vendor_facts:
            source = block_by_id.get(fact.evidence_block_id)
            if (
                source is None
                or fact.evidence_quote not in source.text_content
                or fact.value.casefold() not in source.text_content.casefold()
            ):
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
        for item in case_findings:
            source = block_by_id.get(item.evidence_block_id or "")
            secondary = block_by_id.get(item.secondary_evidence_block_id or "")
            if item.finding_type == "missing_item":
                if item.checklist_item_key not in allowed_checklist:
                    continue
                if (
                    source is not None
                    and item.evidence_quote
                    and item.evidence_quote in source.text_content
                ):
                    location = source.source_location
                    document_ref = source.document_id
                    page_ref = _location_label(location)
                else:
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
        if (
            not report.executive_summary
            or report.executive_summary.startswith("Document evidence extracted.")
            or report.executive_summary.startswith("Automated evidence review draft")
        ):
            report.executive_summary = _executive_summary_draft(
                vendor.legal_name if vendor else "Vendor",
                len(documents),
                case_findings,
            )
        report.assessment = {
            **(report.assessment or {}),
            "automated_findings": len(case_findings),
            "human_review_required": True,
            "vendor_decision": "not_made",
            "model_analysis_status": model_analysis_status,
            "model_analysis_error": model_analysis_error,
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
    except Exception as exc:
        db.rollback()
        failed_documents = list(
            db.scalars(
                select(Document).where(
                    Document.tenant_id == tenant_id,
                    Document.review_case_id == case.id,
                )
            )
        )
        failed_ids = [item.id for item in failed_documents]
        for failed_document in failed_documents:
            failed_document.status = "failed"
        if failed_ids:
            failed_jobs = list(
                db.scalars(
                    select(ProcessingJob).where(
                        ProcessingJob.tenant_id == tenant_id,
                        ProcessingJob.document_id.in_(failed_ids),
                        ProcessingJob.status.in_(["queued", "running", "failed"]),
                    )
                )
            )
            for job in failed_jobs:
                job.status = "failed"
                job.attempts = max(1, job.attempts)
                job.error_code = type(exc).__name__[:100]
                job.error_message = str(exc)[:1000]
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
