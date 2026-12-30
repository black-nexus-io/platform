"""Add tenant-scoped NEXUS API key storage."""

from alembic import op

revision = "0006_nexus_api_keys"
down_revision = "0005_doc_extract"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""CREATE TABLE nexus_api_keys (
        id uuid PRIMARY KEY,
        tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
        user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        name varchar(100) NOT NULL,
        key_prefix varchar(12) NOT NULL,
        key_hash varchar(64) NOT NULL UNIQUE,
        created_at timestamptz NOT NULL DEFAULT now(),
        last_used_at timestamptz,
        revoked_at timestamptz,
        CONSTRAINT uq_nexus_api_key_tenant_id UNIQUE (tenant_id, id)
    )""")
    op.execute(
        "CREATE INDEX ix_nexus_api_keys_owner ON nexus_api_keys(tenant_id, user_id, created_at DESC)"
    )


def downgrade() -> None:
    op.execute("DROP TABLE nexus_api_keys")
