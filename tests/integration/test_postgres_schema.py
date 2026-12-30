import os
import uuid

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError

DATABASE_URL = os.getenv("DATABASE_URL")
RUN_POSTGRES_INTEGRATION = os.getenv("RUN_POSTGRES_INTEGRATION") == "1"
pytestmark = pytest.mark.skipif(
    not RUN_POSTGRES_INTEGRATION or not DATABASE_URL,
    reason="Requires the PostgreSQL service started by Docker Compose in CI",
)


def test_postgresql_schema_pgvector_and_tenant_constraints() -> None:
    assert DATABASE_URL is not None
    engine = create_engine(DATABASE_URL)
    tenant_a, tenant_b, vendor_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    try:
        with engine.begin() as connection:
            extension = connection.execute(
                text("SELECT extname FROM pg_extension WHERE extname = 'vector'")
            ).scalar_one_or_none()
            assert extension == "vector"

            tables = set(
                connection.execute(
                    text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
                ).scalars()
            )
            assert {
                "tenants",
                "users",
                "tenant_memberships",
                "vendors",
                "review_cases",
                "documents",
                "processing_jobs",
                "checklist_templates",
                "checklist_items",
                "audit_events",
                "dossier_reports",
                "dossier_findings",
                "alembic_version",
            }.issubset(tables)

            connection.execute(
                text("INSERT INTO tenants (id, name, slug) VALUES (:id, 'Tenant A', :slug)"),
                {"id": tenant_a, "slug": f"tenant-a-{tenant_a.hex}"},
            )
            connection.execute(
                text("INSERT INTO tenants (id, name, slug) VALUES (:id, 'Tenant B', :slug)"),
                {"id": tenant_b, "slug": f"tenant-b-{tenant_b.hex}"},
            )
            connection.execute(
                text(
                    "INSERT INTO vendors (id, tenant_id, legal_name) VALUES (:id, :tenant, 'Vendor A')"
                ),
                {"id": vendor_id, "tenant": tenant_a},
            )

            with pytest.raises(IntegrityError):
                with connection.begin_nested():
                    connection.execute(
                        text("""INSERT INTO review_cases
                            (id, tenant_id, vendor_id, review_type, review_date)
                            VALUES (:id, :tenant, :vendor, 'onboarding', CURRENT_DATE)"""),
                        {"id": uuid.uuid4(), "tenant": tenant_b, "vendor": vendor_id},
                    )

            review_case_id, document_id = uuid.uuid4(), uuid.uuid4()
            connection.execute(
                text("""INSERT INTO review_cases
                    (id, tenant_id, vendor_id, review_type, review_date)
                    VALUES (:id, :tenant, :vendor, 'onboarding', CURRENT_DATE)"""),
                {"id": review_case_id, "tenant": tenant_a, "vendor": vendor_id},
            )
            connection.execute(
                text("""INSERT INTO documents
                    (id, tenant_id, review_case_id, original_filename, object_key,
                     mime_type, size_bytes, sha256)
                    VALUES (:id, :tenant, :case_id, 'evidence.pdf', :object_key,
                            'application/pdf', 1024, :sha256)"""),
                {
                    "id": document_id,
                    "tenant": tenant_a,
                    "case_id": review_case_id,
                    "object_key": f"tenant-a/{document_id}.pdf",
                    "sha256": "a" * 64,
                },
            )

            with pytest.raises(IntegrityError):
                with connection.begin_nested():
                    connection.execute(
                        text("""INSERT INTO processing_jobs
                            (id, tenant_id, document_id, idempotency_key)
                            VALUES (:id, :tenant, :document, :key)"""),
                        {
                            "id": uuid.uuid4(),
                            "tenant": tenant_b,
                            "document": document_id,
                            "key": f"job-{uuid.uuid4()}",
                        },
                    )

            report_id = uuid.uuid4()
            connection.execute(
                text("""INSERT INTO dossier_reports
                    (id, tenant_id, review_case_id, version, executive_summary)
                    VALUES (:id, :tenant, :case_id, 1, 'Tenant A report')"""),
                {"id": report_id, "tenant": tenant_a, "case_id": review_case_id},
            )

            with pytest.raises(IntegrityError):
                with connection.begin_nested():
                    connection.execute(
                        text("""INSERT INTO dossier_findings
                            (id, tenant_id, report_id, title, severity, description)
                            VALUES (:id, :tenant, :report, 'Cross-tenant finding', 'low', 'Must fail')"""),
                        {
                            "id": uuid.uuid4(),
                            "tenant": tenant_b,
                            "report": report_id,
                        },
                    )
    finally:
        engine.dispose()
