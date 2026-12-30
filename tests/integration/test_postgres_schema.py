"""PostgreSQL and pgvector baseline checks for BLACK NEXUS."""

import os

import pytest
from sqlalchemy import create_engine, text

DATABASE_URL = os.getenv("DATABASE_URL")
RUN_POSTGRES_INTEGRATION = os.getenv("RUN_POSTGRES_INTEGRATION") == "1"
pytestmark = pytest.mark.skipif(
    not RUN_POSTGRES_INTEGRATION or not DATABASE_URL,
    reason="Requires the PostgreSQL service started by Docker Compose in CI",
)


def test_postgresql_core_schema_and_pgvector() -> None:
    assert DATABASE_URL is not None
    engine = create_engine(DATABASE_URL)
    try:
        with engine.connect() as connection:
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
                "nexus_api_keys",
                "alembic_version",
            }.issubset(tables)
            columns = set(
                connection.execute(
                    text(
                        "SELECT column_name FROM information_schema.columns WHERE table_name='nexus_api_keys'"
                    )
                ).scalars()
            )
            assert {"id", "tenant_id", "user_id", "key_prefix", "key_hash", "revoked_at"}.issubset(
                columns
            )
    finally:
        engine.dispose()
