from __future__ import annotations

import os
import uuid
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete
from sqlalchemy.orm import Session

from app.auth import VerifiedPrincipal, get_verified_principal
from app.main import app
from app.models import (
    AuditEvent,
    DossierFinding,
    DossierReport,
    ReviewCase,
    Tenant,
    TenantMembership,
    User,
    Vendor,
)

DATABASE_URL = os.getenv("DATABASE_URL")
RUN_POSTGRES_INTEGRATION = os.getenv("RUN_POSTGRES_INTEGRATION") == "1"
pytestmark = pytest.mark.skipif(
    not RUN_POSTGRES_INTEGRATION or not DATABASE_URL,
    reason="Requires the PostgreSQL integration database",
)


def test_reviewer_approval_and_final_pdf_export() -> None:
    assert DATABASE_URL is not None
    engine = create_engine(DATABASE_URL)
    tenant_id, user_id = uuid.uuid4(), uuid.uuid4()
    vendor_id, case_id, report_id, finding_id = (
        uuid.uuid4(),
        uuid.uuid4(),
        uuid.uuid4(),
        uuid.uuid4(),
    )
    seeded = False
    try:
        with Session(engine) as db:
            db.add(
                Tenant(id=tenant_id, name="Approval export test", slug=f"approval-{tenant_id.hex}")
            )
            db.add(User(id=user_id, email=f"{user_id.hex}@example.test", display_name="Reviewer"))
            db.flush()
            db.add(
                TenantMembership(
                    id=uuid.uuid4(),
                    tenant_id=tenant_id,
                    user_id=user_id,
                    role="reviewer",
                    is_active=True,
                )
            )
            db.add(Vendor(id=vendor_id, tenant_id=tenant_id, legal_name="Approval Test Vendor"))
            db.flush()
            db.add(
                ReviewCase(
                    id=case_id,
                    tenant_id=tenant_id,
                    vendor_id=vendor_id,
                    review_type="onboarding",
                    review_date=date.today(),
                    status="READY_FOR_REVIEW",
                )
            )
            db.flush()
            db.add(
                DossierReport(
                    id=report_id,
                    tenant_id=tenant_id,
                    review_case_id=case_id,
                    version=1,
                    status="draft",
                    executive_summary="Approval and PDF export integration test.",
                    vendor_profile={},
                    assessment={"human_review_required": True, "vendor_decision": "not_made"},
                )
            )
            db.flush()
            db.add(
                DossierFinding(
                    id=finding_id,
                    tenant_id=tenant_id,
                    report_id=report_id,
                    title="Test finding",
                    severity="low",
                    description="A synthetic finding used only to verify reviewer workflow.",
                    finding_type="risk_signal",
                    origin="model",
                    review_status="pending",
                )
            )
            db.commit()
            seeded = True

        app.dependency_overrides[get_verified_principal] = lambda: VerifiedPrincipal(
            user_id=user_id
        )
        with TestClient(app) as client:
            headers = {"X-Tenant-ID": str(tenant_id)}
            blocked = client.post(
                f"/api/v1/review-cases/{case_id}/dossier/approve",
                headers=headers,
            )
            assert blocked.status_code == 409
            assert "human review" in blocked.json()["detail"].lower()

            reviewed = client.post(
                f"/api/v1/dossier/findings/{finding_id}/review",
                params={"decision": "approved"},
                headers=headers,
            )
            assert reviewed.status_code == 200, reviewed.text
            assert reviewed.json()["review_status"] == "approved"

            approved = client.post(
                f"/api/v1/review-cases/{case_id}/dossier/approve",
                headers=headers,
            )
            assert approved.status_code == 200, approved.text
            assert approved.json()["status"] == "approved"

            exported = client.get(
                f"/api/v1/review-cases/{case_id}/dossier/export",
                headers=headers,
            )
            assert exported.status_code == 200, exported.text
            assert exported.headers["content-type"].startswith("application/pdf")
            assert exported.content.startswith(b"%PDF-")
    finally:
        app.dependency_overrides.pop(get_verified_principal, None)
        if seeded:
            with Session(engine) as db:
                db.execute(delete(AuditEvent).where(AuditEvent.tenant_id == tenant_id))
                db.execute(delete(DossierFinding).where(DossierFinding.tenant_id == tenant_id))
                db.execute(delete(DossierReport).where(DossierReport.tenant_id == tenant_id))
                db.execute(delete(ReviewCase).where(ReviewCase.tenant_id == tenant_id))
                db.execute(delete(Vendor).where(Vendor.tenant_id == tenant_id))
                db.execute(delete(TenantMembership).where(TenantMembership.tenant_id == tenant_id))
                db.execute(delete(User).where(User.id == user_id))
                db.execute(delete(Tenant).where(Tenant.id == tenant_id))
                db.commit()
        engine.dispose()
