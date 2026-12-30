"""Add tenant-scoped inference usage ledger."""

from alembic import op

revision = "0007_usage_ledger"
down_revision = "0006_nexus_api_keys"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""CREATE TABLE nexus_usage_ledger (
        id uuid PRIMARY KEY,
        tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
        user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        api_key_id uuid REFERENCES nexus_api_keys(id) ON DELETE SET NULL,
        endpoint varchar(80) NOT NULL,
        model varchar(120) NOT NULL,
        input_tokens bigint NOT NULL DEFAULT 0 CHECK (input_tokens >= 0),
        output_tokens bigint NOT NULL DEFAULT 0 CHECK (output_tokens >= 0),
        duration_ms bigint NOT NULL CHECK (duration_ms >= 0),
        created_at timestamptz NOT NULL DEFAULT now()
    )""")
    op.execute("CREATE INDEX ix_nexus_usage_tenant_created ON nexus_usage_ledger(tenant_id, created_at DESC)")
    op.execute("CREATE INDEX ix_nexus_usage_key_created ON nexus_usage_ledger(api_key_id, created_at DESC)")


def downgrade() -> None:
    op.execute("DROP TABLE nexus_usage_ledger")
