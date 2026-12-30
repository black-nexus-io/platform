from __future__ import annotations

import asyncio
import hashlib
import os
import uuid
from datetime import date
from typing import Any

import httpx
import pytest
from services.worker import pipeline
from sqlalchemy import create_engine, delete, select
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
    Tenant,
    Vendor,
)
from app.storage import create_storage_from_env

DATABASE_URL = os.getenv("DATABASE_URL")
RUN_POSTGRES_INTEGRATION = os.getenv("RUN_POSTGRES_INTEGRATION") == "1"
pytestmark = pytest.mark.skipif(
    not RUN_POSTGRES_INTEGRATION or not DATABASE_URL,
    reason="Requires the PostgreSQL integration database",
)


class FakeResponse:
    def __init__(self, payload: dict[str, Any]) -> None:
        self.payload = payload

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict[str, Any]:
        return self.payload


class FakeModelClient:
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        pass

    async def __aenter__(self) -> FakeModelClient:
        return self

    async def __aexit__(self, *args: Any) -> None:
        return None

    async def post(self, url: str, *, json: dict[str, Any]) -> FakeResponse:
        blocks = json["blocks"]
        first = next(item for item in blocks if item["text"] == "Registration: 12345")
        second = next(item for item in blocks if item["text"] == "Registration: 99999")
        return FakeResponse(
            {
                "vendor_facts": [
                    {
                        "field_key": "registration_number",
                        "value": "12345",
                        "evidence_block_id": first["block_id"],
                        "evidence_quote": "Registration: 12345",
                        "confidence": 0.99,
                    },
                    {
                        "field_key": "invented_field",
                        "value": "not supported",
                        "evidence_block_id": "not-a-real-block",
                        "evidence_quote": "not present",
                        "confidence": 0.99,
                    },
                ],
                "findings": [
                    {
                        "finding_type": "contradiction",
                        "title": "Conflicting registration numbers",
                        "severity": "high",
                        "description": "The two records contain different registration numbers.",
                        "evidence_block_id": first["block_id"],
                        "evidence_quote": "Registration: 12345",
                        "secondary_evidence_block_id": second["block_id"],
                        "secondary_evidence_quote": "Registration: 99999",
                        "confidence": 0.98,
                    },
                    {
                        "finding_type": "missing_item",
                        "title": "ISO 27001 evidence missing",
                        "severity": "medium",
                        "description": "No uploaded evidence block satisfies this checklist item.",
                        "checklist_item_key": "iso_27001",
                        "confidence": 0.9,
                    },
                    {
                        "finding_type": "risk_signal",
                        "title": "Unsupported model claim",
                        "severity": "high",
                        "description": "This claim has no source.",
                        "evidence_block_id": first["block_id"],
                        "evidence_quote": "This text is not present.",
                        "confidence": 0.9,
                    },
                ],
            }
        )


def test_case_processing_persists_only_verifiable_findings(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Any
) -> None:
    assert DATABASE_URL is not None
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("DOCUMENT_STORAGE_DRIVER", "local")
    monkeypatch.setenv("DOCUMENT_STORAGE_PATH", str(tmp_path / "objects"))
    monkeypatch.setenv("MODEL_GATEWAY_URL", "http://model-gateway.test")
    monkeypatch.setattr(httpx, "AsyncClient", FakeModelClient)

    engine = create_engine(DATABASE_URL)
    tenant_id, vendor_id, case_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    doc_ids = [uuid.uuid4(), uuid.uuid4()]
    report_id = uuid.uuid4()
    contents = [
        b"Vendor: Northwind Ltd\nRegistration: 12345",
        b"Vendor: Northwind Ltd\nRegistration: 99999",
    ]
    try:
        with Session(engine) as db:
            tenant = Tenant(id=tenant_id, name="M3 pipeline test", slug=f"m3-{tenant_id.hex}")
            vendor = Vendor(id=vendor_id, tenant_id=tenant_id, legal_name="Northwind Ltd")
            case = ReviewCase(
                id=case_id,
                tenant_id=tenant_id,
                vendor_id=vendor_id,
                review_type="onboarding",
                review_date=date.today(),
            )
            template = ChecklistTemplate(
                id=uuid.uuid4(),
                tenant_id=tenant_id,
                template_key=f"vendor-review:{case_id}",
                name="Vendor evidence",
                version=1,
                is_active=True,
            )
            db.add(tenant)
            db.flush()
            db.add(vendor)
            db.flush()
            db.add_all([case, template])
            db.flush()
            db.add_all(
                [
                    ChecklistItem(
                        id=uuid.uuid4(),
                        template_id=template.id,
                        item_key="company_registration",
                        label="Company registration",
                        required=True,
                    ),
                    ChecklistItem(
                        id=uuid.uuid4(),
                        template_id=template.id,
                        item_key="iso_27001",
                        label="ISO 27001 certificate",
                        required=True,
                    ),
                ]
            )
            report = DossierReport(
                id=report_id,
                tenant_id=tenant_id,
                review_case_id=case_id,
                version=1,
                status="draft",
                executive_summary="Existing report",
                vendor_profile={},
                assessment={},
            )
            db.add(report)
            db.flush()
            manual = DossierFinding(
                id=uuid.uuid4(),
                tenant_id=tenant_id,
                report_id=report_id,
                title="Manual reviewer note",
                severity="low",
                description="Preserve this human-authored note.",
                finding_type="risk_signal",
                origin="manual",
                review_status="pending",
            )
            db.add(manual)

            storage = create_storage_from_env()
            for index, content in enumerate(contents):
                document_id = doc_ids[index]
                object_key = f"{tenant_id}/{case_id}/{document_id}.txt"
                digest = hashlib.sha256(content).hexdigest()
                storage.put(
                    tenant_id=tenant_id,
                    object_key=object_key,
                    content=content,
                    content_type="text/plain",
                    sha256=digest,
                )
                db.add(
                    Document(
                        id=document_id,
                        tenant_id=tenant_id,
                        review_case_id=case_id,
                        original_filename=f"evidence-{index + 1}.txt",
                        object_key=object_key,
                        mime_type="text/plain",
                        size_bytes=len(content),
                        sha256=digest,
                        status="queued",
                    )
                )
                db.add(
                    ProcessingJob(
                        id=uuid.uuid4(),
                        tenant_id=tenant_id,
                        document_id=document_id,
                        idempotency_key=f"m3-test-{document_id}",
                        status="queued",
                        attempts=0,
                    )
                )
            db.commit()

            result = asyncio.run(
                pipeline.process_document(db, tenant_id=tenant_id, document_id=doc_ids[0])
            )
            assert result["documents_processed"] == 2
            assert result["blocks_extracted"] == 4
            assert result["verified_vendor_facts"] == 1
            assert result["findings_created"] == 3
            assert result["human_review_required"] is True

            findings = list(
                db.scalars(
                    select(DossierFinding).where(
                        DossierFinding.tenant_id == tenant_id,
                        DossierFinding.report_id == report_id,
                    )
                )
            )
            assert len(findings) == 4
            assert any(item.title == "Manual reviewer note" for item in findings)
            contradiction = next(item for item in findings if item.finding_type == "contradiction")
            assert contradiction.source_block_id is not None
            assert contradiction.secondary_source_block_id is not None
            assert contradiction.source_excerpt == "Registration: 12345"
            assert contradiction.secondary_source_excerpt == "Registration: 99999"
            assert (
                next(
                    item for item in findings if item.finding_type == "missing_item"
                ).source_block_id
                is None
            )
            assert not any(item.title == "Unsupported model claim" for item in findings)
            assert not any(
                item.title == "Extracted vendor field: invented_field" for item in findings
            )
            assert all(
                item.status == "processed"
                for item in db.scalars(select(Document).where(Document.tenant_id == tenant_id))
            )
            assert all(
                item.status == "succeeded"
                for item in db.scalars(
                    select(ProcessingJob).where(ProcessingJob.tenant_id == tenant_id)
                )
            )
            assert (
                len(
                    list(
                        db.scalars(
                            select(DocumentTextBlock).where(
                                DocumentTextBlock.tenant_id == tenant_id
                            )
                        )
                    )
                )
                == 4
            )
    finally:
        with Session(engine) as cleanup:
            cleanup.execute(delete(DossierFinding).where(DossierFinding.tenant_id == tenant_id))
            cleanup.execute(delete(DossierReport).where(DossierReport.tenant_id == tenant_id))
            cleanup.execute(delete(ProcessingJob).where(ProcessingJob.tenant_id == tenant_id))
            cleanup.execute(
                delete(DocumentTextBlock).where(DocumentTextBlock.tenant_id == tenant_id)
            )
            cleanup.execute(delete(Document).where(Document.tenant_id == tenant_id))
            cleanup.execute(
                delete(ChecklistItem).where(
                    ChecklistItem.template_id.in_(
                        select(ChecklistTemplate.id).where(ChecklistTemplate.tenant_id == tenant_id)
                    )
                )
            )
            cleanup.execute(
                delete(ChecklistTemplate).where(ChecklistTemplate.tenant_id == tenant_id)
            )
            cleanup.execute(delete(ReviewCase).where(ReviewCase.tenant_id == tenant_id))
            cleanup.execute(delete(Vendor).where(Vendor.tenant_id == tenant_id))
            cleanup.execute(delete(Tenant).where(Tenant.id == tenant_id))
            cleanup.commit()
        engine.dispose()
