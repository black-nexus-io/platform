"""PostgreSQL integration coverage for tenant-scoped document ingestion and review."""

import hashlib
import os
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from app.auth import VerifiedPrincipal, get_verified_principal
from app.main import app
from app.storage import create_storage_from_env

DATABASE_URL = os.getenv("DATABASE_URL")
pytestmark = pytest.mark.skipif(
    os.getenv("RUN_POSTGRES_INTEGRATION") != "1" or not DATABASE_URL,
    reason="Requires PostgreSQL 16 + pgvector integration service",
)


def test_document_ingestion_tenant_isolation_and_human_review(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert DATABASE_URL is not None
    monkeypatch.setenv("APP_ENV", "test")
    use_s3 = bool(os.getenv("S3_ENDPOINT_URL"))
    monkeypatch.setenv("DOCUMENT_STORAGE_DRIVER", "s3" if use_s3 else "local")
    monkeypatch.setenv("DOCUMENT_STORAGE_PATH", str(tmp_path / "private-documents"))
    engine = create_engine(DATABASE_URL)
    tenant_a, tenant_b = uuid.uuid4(), uuid.uuid4()
    user_a, user_b = uuid.uuid4(), uuid.uuid4()
    vendor_id, case_id = uuid.uuid4(), uuid.uuid4()
    seeded = False
    try:
        with engine.begin() as connection:
            for tenant_id, suffix in ((tenant_a, "a"), (tenant_b, "b")):
                connection.execute(
                    text("INSERT INTO tenants (id, name, slug) VALUES (:id, :name, :slug)"),
                    {"id": tenant_id, "name": suffix, "slug": f"doc-{suffix}-{tenant_id.hex}"},
                )
            for tenant_id, user_id, suffix in ((tenant_a, user_a, "a"), (tenant_b, user_b, "b")):
                connection.execute(
                    text("INSERT INTO users (id, email, display_name) VALUES (:id, :email, :name)"),
                    {
                        "id": user_id,
                        "email": f"doc-{suffix}-{user_id.hex}@example.test",
                        "name": suffix,
                    },
                )
                connection.execute(
                    text(
                        "INSERT INTO tenant_memberships "
                        "(id, tenant_id, user_id, role, is_active) "
                        "VALUES (:id, :tenant, :user, 'reviewer', true)"
                    ),
                    {"id": uuid.uuid4(), "tenant": tenant_id, "user": user_id},
                )
            connection.execute(
                text(
                    "INSERT INTO vendors (id, tenant_id, legal_name) VALUES (:id, :tenant, :name)"
                ),
                {"id": vendor_id, "tenant": tenant_a, "name": "Document test vendor"},
            )
            connection.execute(
                text(
                    "INSERT INTO review_cases "
                    "(id, tenant_id, vendor_id, review_type, status, review_date) "
                    "VALUES (:id, :tenant, :vendor, 'onboarding', 'DRAFT', CURRENT_DATE)"
                ),
                {"id": case_id, "tenant": tenant_a, "vendor": vendor_id},
            )
        seeded = True

        app.dependency_overrides[get_verified_principal] = lambda: VerifiedPrincipal(user_id=user_a)
        headers_a = {"X-Tenant-ID": str(tenant_a)}
        with TestClient(app) as client:
            pdf = b"%PDF-1.7\nNexus test evidence\n%%EOF"
            upload = client.post(
                f"/api/v1/review-cases/{case_id}/documents",
                headers=headers_a,
                files={"file": ("company-registration.pdf", pdf, "application/pdf")},
                data={"checklist_item_key": "company_registration"},
            )
            assert upload.status_code == 201, upload.text
            document = upload.json()
            assert document["sha256"] == hashlib.sha256(pdf).hexdigest()
            assert document["size_bytes"] == len(pdf)
            assert document["status"] == "queued"
            stored = (
                tmp_path
                / "private-documents"
                / str(tenant_a)
                / str(case_id)
                / f"{document['id']}.pdf"
            )
            if not use_s3:
                assert stored.read_bytes() == pdf
            downloaded = client.get(
                f"/api/v1/documents/{document['id']}/download", headers=headers_a
            )
            assert downloaded.status_code == 200, downloaded.text
            assert downloaded.content == pdf
            assert downloaded.headers["x-content-type-options"] == "nosniff"
            assert downloaded.headers["x-content-sha256"] == document["sha256"]
            tampered = b"%PDF-1.7\\nTampered evidence\\n%%EOF"
            create_storage_from_env().put(
                tenant_id=tenant_a,
                object_key=f"{tenant_a}/{case_id}/{document['id']}.pdf",
                content=tampered,
                content_type="application/pdf",
                sha256=hashlib.sha256(tampered).hexdigest(),
            )
            integrity_check = client.get(
                f"/api/v1/documents/{document['id']}/download", headers=headers_a
            )
            assert integrity_check.status_code == 500

            workspace = client.get(f"/api/v1/review-cases/{case_id}/workspace", headers=headers_a)
            assert workspace.status_code == 200, workspace.text
            assert len(workspace.json()["checklist"]) == 5
            assert len(workspace.json()["documents"]) == 1
            registration_item = next(
                item
                for item in workspace.json()["checklist"]
                if item["key"] == "company_registration"
            )
            assert registration_item["documents"][0]["id"] == document["id"]

            app.dependency_overrides[get_verified_principal] = lambda: VerifiedPrincipal(
                user_id=user_b
            )
            headers_b = {"X-Tenant-ID": str(tenant_b)}
            assert (
                client.get(
                    f"/api/v1/review-cases/{case_id}/workspace", headers=headers_b
                ).status_code
                == 404
            )
            assert (
                client.get(
                    f"/api/v1/documents/{document['id']}/download", headers=headers_b
                ).status_code
                == 404
            )

            app.dependency_overrides[get_verified_principal] = lambda: VerifiedPrincipal(
                user_id=user_a
            )
            report = client.put(
                f"/api/v1/review-cases/{case_id}/dossier",
                headers=headers_a,
                json={
                    "executive_summary": "Evidence received and recorded.",
                    "vendor_profile": {},
                    "assessment": {},
                },
            )
            assert report.status_code == 200, report.text
            finding = client.post(
                f"/api/v1/review-cases/{case_id}/dossier/findings",
                headers=headers_a,
                json={
                    "title": "Registration evidence captured",
                    "severity": "low",
                    "description": "Registration document is attached.",
                    "document_id": document["id"],
                    "page_reference": "Page 1",
                },
            )
            assert finding.status_code == 201, finding.text
            finding_id = finding.json()["id"]
            reviewed = client.post(
                f"/api/v1/dossier/findings/{finding_id}/review?decision=approved",
                headers=headers_a,
            )
            assert reviewed.status_code == 200, reviewed.text
            assert reviewed.json()["review_status"] == "approved"
            approved_report = client.post(
                f"/api/v1/review-cases/{case_id}/dossier/approve",
                headers=headers_a,
            )
            assert approved_report.status_code == 200, approved_report.text
            assert approved_report.json()["status"] == "approved"
            exported = client.get(
                f"/api/v1/review-cases/{case_id}/dossier/export", headers=headers_a
            )
            assert exported.status_code == 200, exported.text
            assert exported.headers["content-type"] == "application/pdf"
            assert exported.content.startswith(b"%PDF-")
    finally:
        app.dependency_overrides.pop(get_verified_principal, None)
        if seeded:
            with engine.begin() as connection:
                connection.execute(
                    text("DELETE FROM audit_events WHERE tenant_id IN (:a, :b)"),
                    {"a": tenant_a, "b": tenant_b},
                )
                connection.execute(
                    text("DELETE FROM dossier_findings WHERE tenant_id IN (:a, :b)"),
                    {"a": tenant_a, "b": tenant_b},
                )
                connection.execute(
                    text("DELETE FROM review_cases WHERE tenant_id = :tenant"), {"tenant": tenant_a}
                )
                connection.execute(
                    text("DELETE FROM vendors WHERE tenant_id = :tenant"), {"tenant": tenant_a}
                )
                connection.execute(
                    text("DELETE FROM tenant_memberships WHERE tenant_id IN (:a, :b)"),
                    {"a": tenant_a, "b": tenant_b},
                )
                connection.execute(
                    text("DELETE FROM users WHERE id IN (:a, :b)"), {"a": user_a, "b": user_b}
                )
                connection.execute(
                    text("DELETE FROM tenants WHERE id IN (:a, :b)"), {"a": tenant_a, "b": tenant_b}
                )
        engine.dispose()
