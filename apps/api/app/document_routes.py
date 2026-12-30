"""Document ingestion, dossier and human-review endpoints."""

from __future__ import annotations

import hashlib
import json
from io import BytesIO
from pathlib import Path
from typing import Annotated, Any
from urllib.parse import quote
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import TenantAccess, get_tenant_access, require_reviewer, require_writer
from app.db import get_db
from app.models import (
    AuditEvent,
    ChecklistItem,
    ChecklistTemplate,
    Document,
    DocumentTextBlock,
    DossierFinding,
    DossierReport,
    ProcessingJob,
    ReviewCase,
)
from app.storage import StorageError, create_storage_from_env

router = APIRouter(prefix="/api/v1")
TenantDep = Annotated[TenantAccess, Depends(get_tenant_access)]
DbDep = Annotated[Session, Depends(get_db)]
FileDep = Annotated[UploadFile, File()]
MAX_UPLOAD_BYTES = 20 * 1024 * 1024
ALLOWED = {
    ".pdf": {"application/pdf", "application/x-pdf"},
    ".docx": {"application/vnd.openxmlformats-officedocument.wordprocessingml.document"},
    ".txt": {"text/plain"},
    ".csv": {"text/csv", "application/csv", "text/plain", "application/vnd.ms-excel"},
    ".xlsx": {"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"},
}
CHECKLIST = (
    ("company_registration", "Company registration"),
    ("financial_statements", "Financial statements"),
    ("iso_27001", "ISO 27001 certificate"),
    ("cyber_insurance", "Cyber insurance"),
    ("dpa_sla", "Data processing agreement / SLA"),
)


class ReportInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    executive_summary: str = Field(min_length=1, max_length=20000)
    vendor_profile: dict[str, Any] = Field(default_factory=dict)
    assessment: dict[str, Any] = Field(default_factory=dict)


class FindingInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=300)
    severity: str = Field(pattern="^(low|medium|high|critical|informational)$")
    description: str = Field(min_length=1, max_length=10000)
    document_id: UUID | None = None
    page_reference: str | None = Field(default=None, max_length=100)
    source_excerpt: str | None = Field(default=None, max_length=2000)


def sha256_digest(content: bytes) -> str:
    """Return the lowercase SHA-256 digest for uploaded bytes."""
    return hashlib.sha256(content).hexdigest()


def validate_upload_metadata(filename: str, content_type: str, size_bytes: int) -> None:
    """Validate extension, declared media type and upload size."""
    suffix = Path(filename).suffix.lower()
    if not filename or suffix not in ALLOWED:
        raise HTTPException(status_code=415, detail="Unsupported file extension")
    if content_type.lower() not in ALLOWED[suffix]:
        raise HTTPException(
            status_code=415, detail="File media type does not match the allowed format"
        )
    if size_bytes <= 0:
        raise HTTPException(status_code=422, detail="Empty files are not accepted")
    if size_bytes > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Maximum upload size is 20 MiB")


def _case(db: Session, tenant_id: UUID, case_id: UUID) -> ReviewCase:
    item = db.scalar(
        select(ReviewCase).where(ReviewCase.tenant_id == tenant_id, ReviewCase.id == case_id)
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Review case not found")
    return item


def _audit(
    access: TenantAccess,
    entity: str,
    entity_id: UUID,
    action: str,
    metadata: dict[str, Any] | None = None,
) -> AuditEvent:
    return AuditEvent(
        id=uuid4(),
        tenant_id=access.tenant_id,
        actor_user_id=access.user_id,
        entity_type=entity,
        entity_id=entity_id,
        action=action,
        metadata_json=metadata or {},
    )


def _ensure_checklist(db: Session, tenant_id: UUID, case_id: UUID) -> ChecklistTemplate:
    key = f"vendor-review:{case_id}"
    template = db.scalar(
        select(ChecklistTemplate).where(
            ChecklistTemplate.tenant_id == tenant_id,
            ChecklistTemplate.template_key == key,
            ChecklistTemplate.version == 1,
        )
    )
    if template is None:
        template = ChecklistTemplate(
            id=uuid4(),
            tenant_id=tenant_id,
            template_key=key,
            name="Vendor due diligence evidence",
            version=1,
            is_active=True,
        )
        db.add(template)
        db.flush()
        for item_key, label in CHECKLIST:
            db.add(
                ChecklistItem(
                    id=uuid4(),
                    template_id=template.id,
                    item_key=item_key,
                    label=label,
                    description=f"Upload current evidence for {label.lower()}.",
                    required=True,
                    applicability={},
                )
            )
        db.flush()
    return template


@router.get("/review-cases/{case_id}/workspace")
def get_workspace(case_id: UUID, access: TenantDep, db: DbDep) -> dict[str, Any]:
    case = _case(db, access.tenant_id, case_id)
    template = _ensure_checklist(db, access.tenant_id, case_id)
    db.commit()
    items = list(
        db.scalars(
            select(ChecklistItem)
            .where(ChecklistItem.template_id == template.id)
            .order_by(ChecklistItem.item_key)
        )
    )
    docs = list(
        db.scalars(
            select(Document)
            .where(Document.tenant_id == access.tenant_id, Document.review_case_id == case_id)
            .order_by(Document.created_at)
        )
    )
    report = db.scalar(
        select(DossierReport)
        .where(
            DossierReport.tenant_id == access.tenant_id,
            DossierReport.review_case_id == case_id,
        )
        .order_by(DossierReport.version.desc())
    )
    findings = (
        []
        if report is None
        else list(
            db.scalars(
                select(DossierFinding)
                .where(
                    DossierFinding.tenant_id == access.tenant_id,
                    DossierFinding.report_id == report.id,
                )
                .order_by(DossierFinding.created_at)
            )
        )
    )
    source_block_ids = {
        block_id
        for finding in findings
        for block_id in (finding.source_block_id, finding.secondary_source_block_id)
        if block_id is not None
    }
    source_blocks = (
        list(
            db.scalars(
                select(DocumentTextBlock).where(
                    DocumentTextBlock.tenant_id == access.tenant_id,
                    DocumentTextBlock.id.in_(source_block_ids),
                )
            )
        )
        if source_block_ids
        else []
    )
    document_by_id = {document.id: document for document in docs}
    source_filename_by_block = {
        block.id: document_by_id[block.document_id].original_filename
        for block in source_blocks
        if block.document_id in document_by_id
    }
    return {
        "case_id": str(case.id),
        "checklist": [
            {
                "id": str(i.id),
                "key": i.item_key,
                "label": i.label,
                "required": i.required,
                "documents": [
                    {
                        "id": str(d.id),
                        "filename": d.original_filename,
                        "status": d.status,
                        "sha256": d.sha256,
                        "size_bytes": d.size_bytes,
                        "checklist_item_key": d.checklist_item_key,
                    }
                    for d in docs
                    if d.checklist_item_key == i.item_key
                ],
            }
            for i in items
        ],
        "documents": [
            {
                "id": str(d.id),
                "filename": d.original_filename,
                "mime_type": d.mime_type,
                "size_bytes": d.size_bytes,
                "sha256": d.sha256,
                "status": d.status,
                "checklist_item_key": d.checklist_item_key,
            }
            for d in docs
        ],
        "report": None
        if report is None
        else {
            "id": str(report.id),
            "version": report.version,
            "status": report.status,
            "executive_summary": report.executive_summary,
            "vendor_profile": report.vendor_profile,
            "assessment": report.assessment,
        },
        "findings": [
            {
                "id": str(f.id),
                "title": f.title,
                "severity": f.severity,
                "description": f.description,
                "document_id": str(f.document_id) if f.document_id else None,
                "page_reference": f.page_reference,
                "source_excerpt": f.source_excerpt,
                "source_filename": (
                    source_filename_by_block.get(f.source_block_id)
                    if f.source_block_id is not None
                    else None
                ),
                "secondary_source_filename": (
                    source_filename_by_block.get(f.secondary_source_block_id)
                    if f.secondary_source_block_id is not None
                    else None
                ),
                "finding_type": f.finding_type,
                "source_location": f.source_location,
                "secondary_source_location": f.secondary_source_location,
                "secondary_source_excerpt": f.secondary_source_excerpt,
                "confidence": float(f.confidence) if f.confidence is not None else None,
                "origin": f.origin,
                "review_status": f.review_status,
            }
            for f in findings
        ],
    }


def _checklist_key(filename: str) -> str:
    name = filename.lower()
    if "iso" in name or "27001" in name:
        return "iso_27001"
    if "insurance" in name or "cyber" in name:
        return "cyber_insurance"
    if "dpa" in name or "sla" in name or "data_processing" in name:
        return "dpa_sla"
    if "financial" in name or "statement" in name or "annual_report" in name:
        return "financial_statements"
    if "registration" in name or "incorporation" in name or "registry" in name:
        return "company_registration"
    return ""


@router.post("/review-cases/{case_id}/documents", status_code=status.HTTP_201_CREATED)
async def upload_document(
    case_id: UUID,
    access: TenantDep,
    db: DbDep,
    file: FileDep,
    checklist_item_key: Annotated[str | None, Form()] = None,
) -> dict[str, Any]:
    require_writer(access)
    case = _case(db, access.tenant_id, case_id)
    if checklist_item_key is not None and checklist_item_key not in {key for key, _ in CHECKLIST}:
        raise HTTPException(status_code=422, detail="Unknown checklist item key")
    filename = Path((file.filename or "").replace(chr(92), "/")).name
    suffix = Path(filename).suffix.lower()
    declared_type = (file.content_type or "").lower()
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    validate_upload_metadata(filename, declared_type, len(content))
    if suffix == ".pdf" and not content.startswith(b"%PDF-"):
        raise HTTPException(status_code=415, detail="PDF signature is invalid")
    if suffix in {".docx", ".xlsx"} and not content.startswith(bytes((0x50, 0x4B, 0x03, 0x04))):
        raise HTTPException(status_code=415, detail="Office document signature is invalid")
    if suffix in {".txt", ".csv"}:
        try:
            content.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise HTTPException(
                status_code=415, detail="Text files must use UTF-8 encoding"
            ) from exc
    digest = sha256_digest(content)
    document_id = uuid4()
    object_key = f"{access.tenant_id}/{case_id}/{document_id}{suffix}"
    try:
        storage = create_storage_from_env()
        storage.put(
            tenant_id=access.tenant_id,
            object_key=object_key,
            content=content,
            content_type=declared_type,
            sha256=digest,
        )
    except StorageError as exc:
        raise HTTPException(
            status_code=503, detail="Private document storage is unavailable"
        ) from exc
    entity = Document(
        id=document_id,
        tenant_id=access.tenant_id,
        review_case_id=case_id,
        original_filename=filename,
        object_key=object_key,
        mime_type=declared_type,
        size_bytes=len(content),
        sha256=digest,
        checklist_item_key=checklist_item_key,
        status="queued",
        uploaded_by=access.user_id,
    )
    job = ProcessingJob(
        id=uuid4(),
        tenant_id=access.tenant_id,
        document_id=document_id,
        idempotency_key=f"ingest:{document_id}",
        status="queued",
        attempts=0,
    )
    db.add_all(
        [
            entity,
            job,
            _audit(
                access,
                "document",
                document_id,
                "document.uploaded",
                {
                    "filename": filename,
                    "size_bytes": len(content),
                    "sha256": digest,
                },
            ),
        ]
    )
    try:
        _ensure_checklist(db, access.tenant_id, case_id)
        if case.status == "DRAFT":
            case.status = "DOCUMENTS_UPLOADED"
            db.add(_audit(access, "review_case", case.id, "review_case.documents_uploaded"))
        db.commit()
    except Exception:
        db.rollback()
        try:
            storage.delete(tenant_id=access.tenant_id, object_key=object_key)
        except StorageError:
            pass
        raise
    return {
        "id": str(document_id),
        "filename": filename,
        "size_bytes": len(content),
        "sha256": digest,
        "checklist_item_key": checklist_item_key,
        "status": "queued",
        "job_id": str(job.id),
    }


@router.get("/documents/{document_id}/download")
def download_document(document_id: UUID, access: TenantDep, db: DbDep) -> Response:
    doc = db.scalar(
        select(Document).where(Document.tenant_id == access.tenant_id, Document.id == document_id)
    )
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found")
    if not doc.object_key.startswith(f"{access.tenant_id}/"):
        raise HTTPException(status_code=404, detail="Stored document not found")
    try:
        storage = create_storage_from_env()
        content = storage.get(tenant_id=access.tenant_id, object_key=doc.object_key)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Stored document not found") from exc
    except PermissionError as exc:
        raise HTTPException(status_code=404, detail="Stored document not found") from exc
    except StorageError as exc:
        raise HTTPException(status_code=503, detail="Document storage is unavailable") from exc
    if sha256_digest(content) != doc.sha256:
        raise HTTPException(status_code=500, detail="Stored document integrity check failed")
    return Response(
        content,
        media_type=doc.mime_type,
        headers={
            "Content-Disposition": "attachment; filename*=UTF-8''" + quote(doc.original_filename),
            "X-Content-Type-Options": "nosniff",
            "X-Content-SHA256": doc.sha256,
        },
    )


@router.put("/review-cases/{case_id}/dossier")
def save_dossier(
    case_id: UUID, payload: ReportInput, access: TenantDep, db: DbDep
) -> dict[str, Any]:
    require_writer(access)
    case = _case(db, access.tenant_id, case_id)
    latest = db.scalar(
        select(DossierReport)
        .where(
            DossierReport.tenant_id == access.tenant_id,
            DossierReport.review_case_id == case_id,
        )
        .order_by(DossierReport.version.desc())
    )
    version = 1 if latest is None else latest.version + 1
    report = DossierReport(
        id=uuid4(),
        tenant_id=access.tenant_id,
        review_case_id=case_id,
        version=version,
        status="draft",
        executive_summary=payload.executive_summary,
        vendor_profile=payload.vendor_profile,
        assessment=payload.assessment,
        created_by=access.user_id,
    )
    db.add_all(
        [report, _audit(access, "dossier_report", report.id, "dossier.saved", {"version": version})]
    )
    if case.status in {"DRAFT", "DOCUMENTS_UPLOADED"}:
        case.status = "PROCESSING"
    db.commit()
    return {"id": str(report.id), "version": version, "status": report.status}


@router.post("/review-cases/{case_id}/dossier/findings", status_code=status.HTTP_201_CREATED)
def create_finding(
    case_id: UUID, payload: FindingInput, access: TenantDep, db: DbDep
) -> dict[str, Any]:
    require_writer(access)
    _case(db, access.tenant_id, case_id)
    report = db.scalar(
        select(DossierReport)
        .where(
            DossierReport.tenant_id == access.tenant_id,
            DossierReport.review_case_id == case_id,
        )
        .order_by(DossierReport.version.desc())
    )
    if report is None:
        raise HTTPException(status_code=409, detail="Save a dossier report before adding findings")
    if (
        payload.document_id is not None
        and db.scalar(
            select(Document.id).where(
                Document.tenant_id == access.tenant_id,
                Document.review_case_id == case_id,
                Document.id == payload.document_id,
            )
        )
        is None
    ):
        raise HTTPException(status_code=404, detail="Source document not found in this review")
    finding = DossierFinding(
        id=uuid4(),
        tenant_id=access.tenant_id,
        report_id=report.id,
        document_id=payload.document_id,
        title=payload.title,
        severity=payload.severity,
        description=payload.description,
        page_reference=payload.page_reference,
        source_excerpt=payload.source_excerpt,
        review_status="pending",
    )
    db.add_all([finding, _audit(access, "dossier_finding", finding.id, "finding.created")])
    db.commit()
    return {"id": str(finding.id), "review_status": finding.review_status}


@router.post("/dossier/findings/{finding_id}/review")
def review_finding(finding_id: UUID, decision: str, access: TenantDep, db: DbDep) -> dict[str, Any]:
    require_reviewer(access)
    if decision not in {"approved", "rejected"}:
        raise HTTPException(status_code=422, detail="Decision must be approved or rejected")
    finding = db.scalar(
        select(DossierFinding).where(
            DossierFinding.tenant_id == access.tenant_id, DossierFinding.id == finding_id
        )
    )
    if finding is None:
        raise HTTPException(status_code=404, detail="Finding not found")
    if finding.review_status != "pending":
        raise HTTPException(status_code=409, detail="Finding has already been reviewed")
    finding.review_status = decision
    finding.reviewed_by = access.user_id
    db.add(_audit(access, "dossier_finding", finding.id, f"finding.{decision}"))
    db.commit()
    return {"id": str(finding.id), "review_status": finding.review_status}


@router.post("/review-cases/{case_id}/dossier/approve")
def approve_dossier(case_id: UUID, access: TenantDep, db: DbDep) -> dict[str, Any]:
    """Require a designated reviewer to approve the complete dossier version."""
    require_reviewer(access)
    _case(db, access.tenant_id, case_id)
    report = db.scalar(
        select(DossierReport)
        .where(
            DossierReport.tenant_id == access.tenant_id,
            DossierReport.review_case_id == case_id,
        )
        .order_by(DossierReport.version.desc())
    )
    if report is None:
        raise HTTPException(status_code=404, detail="Dossier report not found")
    findings = list(
        db.scalars(
            select(DossierFinding).where(
                DossierFinding.tenant_id == access.tenant_id,
                DossierFinding.report_id == report.id,
            )
        )
    )
    if any(item.review_status == "pending" for item in findings):
        raise HTTPException(
            status_code=409, detail="All findings require human review before dossier approval"
        )
    if report.status == "approved":
        raise HTTPException(status_code=409, detail="Dossier version is already approved")
    report.status = "approved"
    db.add(
        _audit(access, "dossier_report", report.id, "dossier.approved", {"version": report.version})
    )
    db.commit()
    return {"id": str(report.id), "version": report.version, "status": report.status}


@router.get("/review-cases/{case_id}/dossier/export")
def export_dossier(case_id: UUID, access: TenantDep, db: DbDep) -> Response:
    """Render a reviewer-cleared dossier as a downloadable PDF."""
    _case(db, access.tenant_id, case_id)
    report = db.scalar(
        select(DossierReport)
        .where(
            DossierReport.tenant_id == access.tenant_id,
            DossierReport.review_case_id == case_id,
        )
        .order_by(DossierReport.version.desc())
    )
    if report is None:
        raise HTTPException(status_code=404, detail="Dossier report not found")
    findings = list(
        db.scalars(
            select(DossierFinding).where(
                DossierFinding.tenant_id == access.tenant_id,
                DossierFinding.report_id == report.id,
            )
        )
    )
    if report.status != "approved":
        raise HTTPException(
            status_code=409, detail="Dossier must be approved by a reviewer before export"
        )
    if any(f.review_status == "pending" for f in findings):
        raise HTTPException(
            status_code=409, detail="All findings require human review before export"
        )

    from xml.sax.saxutils import escape

    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer, pagesize=A4, rightMargin=48, leftMargin=48, topMargin=48, bottomMargin=48
    )
    styles = getSampleStyleSheet()
    story = [
        Paragraph("BLACK NEXUS", styles["Title"]),
        Paragraph("VENDOR DUE DILIGENCE / CONTROLLED DOSSIER", styles["Heading3"]),
        Spacer(1, 16),
        Paragraph("Vendor Dossier", styles["Heading1"]),
        Paragraph(f"Report version {report.version} · Case {case_id}", styles["Normal"]),
        Spacer(1, 14),
        Paragraph("Executive summary", styles["Heading2"]),
        Paragraph(escape(report.executive_summary).replace("\\n", "<br/>"), styles["BodyText"]),
        Spacer(1, 12),
        Paragraph("Vendor profile", styles["Heading2"]),
        Paragraph(escape(json.dumps(report.vendor_profile, indent=2)), styles["Code"]),
        Spacer(1, 12),
        Paragraph("Assessment", styles["Heading2"]),
        Paragraph(escape(json.dumps(report.assessment, indent=2)), styles["Code"]),
        Spacer(1, 12),
        Paragraph("Human-reviewed findings", styles["Heading2"]),
    ]
    rows: list[list[str | Paragraph]] = [["Severity", "Finding", "Disposition", "Source reference"]]
    for finding in findings:
        source = finding.page_reference or ""
        if finding.document_id:
            source_doc = db.scalar(
                select(Document).where(
                    Document.tenant_id == access.tenant_id,
                    Document.id == finding.document_id,
                )
            )
            if source_doc is not None:
                source = f"{source_doc.original_filename} {source}".strip()
        rows.append(
            [
                finding.severity.upper(),
                Paragraph(
                    escape(finding.title) + "<br/>" + escape(finding.description),
                    styles["BodyText"],
                ),
                finding.review_status.upper(),
                Paragraph(escape(source or "Not specified"), styles["BodyText"]),
            ]
        )
    table = Table(rows, repeatRows=1, colWidths=[62, 210, 70, 110])
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#202020")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#888888")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("PADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    story.append(table)
    story.extend(
        [
            Spacer(1, 20),
            Paragraph(
                "This dossier is an evidence record. Final vendor disposition remains subject to the organisation's authorised human reviewer.",
                styles["Italic"],
            ),
        ]
    )
    document.build(story)
    return Response(
        buffer.getvalue(),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="vendor-dossier-{case_id}.pdf"',
            "X-Content-Type-Options": "nosniff",
        },
    )
