"""PostgreSQL integration tests for tenant isolation and audited API behavior."""

import os
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from app.auth import VerifiedPrincipal, get_verified_principal
from app.main import app

DATABASE_URL = os.getenv("DATABASE_URL")
RUN_POSTGRES_INTEGRATION = os.getenv("RUN_POSTGRES_INTEGRATION") == "1"
pytestmark = pytest.mark.skipif(
    not RUN_POSTGRES_INTEGRATION or not DATABASE_URL,
    reason="Requires the PostgreSQL service started by Docker Compose in CI",
)


def test_tenant_scoped_vendor_and_review_case_mutations() -> None:
    assert DATABASE_URL is not None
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
                    {"id": tenant_id, "name": suffix, "slug": f"{suffix}-{tenant_id.hex}"},
                )
            for user_id, suffix in ((user_a, "a"), (user_b, "b")):
                connection.execute(
                    text("INSERT INTO users (id, email, display_name) VALUES (:id, :email, :name)"),
                    {
                        "id": user_id,
                        "email": f"{suffix}-{user_id.hex}@example.test",
                        "name": suffix,
                    },
                )
                connection.execute(
                    text(
                        "INSERT INTO tenant_memberships "
                        "(id, tenant_id, user_id, role, is_active) "
                        "VALUES (:id, :tenant, :user, 'admin', true)"
                    ),
                    {
                        "id": uuid.uuid4(),
                        "tenant": tenant_a if suffix == "a" else tenant_b,
                        "user": user_id,
                    },
                )
        seeded = True

        def as_user_a() -> VerifiedPrincipal:
            return VerifiedPrincipal(user_id=user_a)

        app.dependency_overrides[get_verified_principal] = as_user_a
        with TestClient(app) as client:
            headers_a = {"X-Tenant-ID": str(tenant_a)}
            headers_b = {"X-Tenant-ID": str(tenant_b)}
            created_vendor = client.post(
                "/api/v1/vendors",
                headers=headers_a,
                json={"legal_name": "Tenant A vendor"},
            )
            assert created_vendor.status_code == 201, created_vendor.text
            vendor_id = uuid.UUID(created_vendor.json()["id"])
            duplicate_vendor = client.post(
                "/api/v1/vendors",
                headers=headers_a,
                json={"legal_name": "TENANT A VENDOR"},
            )
            assert duplicate_vendor.status_code == 409, duplicate_vendor.text

            # Identity A cannot select tenant B without an active membership.
            assert client.get("/api/v1/vendors", headers=headers_b).status_code == 403
            assert client.get(f"/api/v1/vendors/{vendor_id}", headers=headers_a).status_code == 200
            assert client.get(f"/api/v1/vendors/{vendor_id}", headers=headers_b).status_code == 403
            assert (
                client.post(
                    "/api/v1/vendors",
                    headers=headers_a,
                    json={"legal_name": "Spoofed", "tenant_id": str(tenant_b)},
                ).status_code
                == 422
            )
            updated_vendor = client.patch(
                f"/api/v1/vendors/{vendor_id}",
                headers=headers_a,
                json={"display_name": "A vendor alias"},
            )
            assert updated_vendor.status_code == 200, updated_vendor.text
            assert updated_vendor.json()["display_name"] == "A vendor alias"

            created_case = client.post(
                "/api/v1/review-cases",
                headers=headers_a,
                json={
                    "vendor_id": str(vendor_id),
                    "review_type": "onboarding",
                    "review_date": "2026-12-29",
                },
            )
            assert created_case.status_code == 201, created_case.text
            assert created_case.json()["status"] == "DRAFT"
            case_id = uuid.UUID(created_case.json()["id"])

            # A tenant B member cannot query or mutate tenant A records.
            app.dependency_overrides[get_verified_principal] = lambda: VerifiedPrincipal(
                user_id=user_b
            )
            assert client.get("/api/v1/vendors", headers=headers_b).json() == []
            assert client.get(f"/api/v1/vendors/{vendor_id}", headers=headers_b).status_code == 404
            assert (
                client.get(f"/api/v1/review-cases/{case_id}", headers=headers_b).status_code == 404
            )
            assert (
                client.patch(
                    f"/api/v1/review-cases/{case_id}",
                    headers=headers_b,
                    json={"status": "APPROVED"},
                ).status_code
                == 404
            )
            assert (
                client.delete(f"/api/v1/review-cases/{case_id}", headers=headers_b).status_code
                == 404
            )
            assert (
                client.post(
                    "/api/v1/review-cases",
                    headers=headers_b,
                    json={
                        "vendor_id": str(vendor_id),
                        "review_type": "renewal",
                        "review_date": "2026-12-29",
                    },
                ).status_code
                == 404
            )
            with engine.begin() as connection:
                connection.execute(
                    text(
                        "UPDATE tenant_memberships SET role = 'viewer' "
                        "WHERE tenant_id = :tenant AND user_id = :user"
                    ),
                    {"tenant": tenant_b, "user": user_b},
                )
            assert client.get("/api/v1/vendors", headers=headers_b).status_code == 200
            assert (
                client.post(
                    "/api/v1/vendors",
                    headers=headers_b,
                    json={"legal_name": "Viewer write denied"},
                ).status_code
                == 403
            )
            with engine.begin() as connection:
                connection.execute(
                    text(
                        "UPDATE tenant_memberships SET is_active = false "
                        "WHERE tenant_id = :tenant AND user_id = :user"
                    ),
                    {"tenant": tenant_b, "user": user_b},
                )
            assert client.get("/api/v1/vendors", headers=headers_b).status_code == 403
            with engine.begin() as connection:
                connection.execute(
                    text(
                        "UPDATE tenant_memberships SET is_active = true, role = 'admin' "
                        "WHERE tenant_id = :tenant AND user_id = :user"
                    ),
                    {"tenant": tenant_b, "user": user_b},
                )

            app.dependency_overrides[get_verified_principal] = as_user_a
            assert (
                client.patch(
                    f"/api/v1/review-cases/{case_id}",
                    headers=headers_a,
                    json={"status": "APPROVED"},
                ).status_code
                == 409
            )
            moved_case = client.patch(
                f"/api/v1/review-cases/{case_id}",
                headers=headers_a,
                json={"status": "DOCUMENTS_UPLOADED"},
            )
            assert moved_case.status_code == 200, moved_case.text
            for state in ("PROCESSING", "READY_FOR_REVIEW", "IN_REVIEW"):
                moved_case = client.patch(
                    f"/api/v1/review-cases/{case_id}",
                    headers=headers_a,
                    json={"status": state},
                )
                assert moved_case.status_code == 200, moved_case.text
                assert moved_case.json()["status"] == state
            assert (
                client.patch(
                    f"/api/v1/review-cases/{case_id}",
                    headers=headers_a,
                    json={"status": "APPROVED"},
                ).status_code
                == 403
            )
            with engine.begin() as connection:
                connection.execute(
                    text(
                        "UPDATE tenant_memberships SET role = 'reviewer' "
                        "WHERE tenant_id = :tenant AND user_id = :user"
                    ),
                    {"tenant": tenant_a, "user": user_a},
                )
            approved_case = client.patch(
                f"/api/v1/review-cases/{case_id}",
                headers=headers_a,
                json={"status": "APPROVED"},
            )
            assert approved_case.status_code == 200, approved_case.text
            exported_case = client.patch(
                f"/api/v1/review-cases/{case_id}",
                headers=headers_a,
                json={"status": "DOSSIER_EXPORTED"},
            )
            assert exported_case.status_code == 200, exported_case.text
            archived_vendor = client.post(f"/api/v1/vendors/{vendor_id}/archive", headers=headers_a)
            assert archived_vendor.status_code == 200, archived_vendor.text
            assert archived_vendor.json()["status"] == "archived"
            assert archived_vendor.json()["archived_at"] is not None
            assert (
                client.delete(f"/api/v1/vendors/{vendor_id}", headers=headers_a).status_code == 409
            )

        with engine.connect() as connection:
            audit_count = connection.execute(
                text(
                    """SELECT count(*) FROM audit_events
                    WHERE tenant_id = :tenant AND entity_id IN (:vendor, :case)"""
                ),
                {"tenant": tenant_a, "vendor": vendor_id, "case": case_id},
            ).scalar_one()
            assert audit_count == 10
    finally:
        app.dependency_overrides.pop(get_verified_principal, None)
        if seeded:
            with engine.begin() as connection:
                connection.execute(
                    text("DELETE FROM audit_events WHERE tenant_id IN (:a, :b)"),
                    {"a": tenant_a, "b": tenant_b},
                )
                connection.execute(
                    text("DELETE FROM review_cases WHERE tenant_id IN (:a, :b)"),
                    {"a": tenant_a, "b": tenant_b},
                )
                connection.execute(
                    text("DELETE FROM vendors WHERE tenant_id IN (:a, :b)"),
                    {"a": tenant_a, "b": tenant_b},
                )
                connection.execute(
                    text("DELETE FROM tenant_memberships WHERE tenant_id IN (:a, :b)"),
                    {"a": tenant_a, "b": tenant_b},
                )
                connection.execute(
                    text("DELETE FROM users WHERE id IN (:a, :b)"),
                    {"a": user_a, "b": user_b},
                )
                connection.execute(
                    text("DELETE FROM tenants WHERE id IN (:a, :b)"),
                    {"a": tenant_a, "b": tenant_b},
                )
        engine.dispose()
