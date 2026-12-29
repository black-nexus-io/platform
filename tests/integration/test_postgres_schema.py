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
    finally:
        engine.dispose()
