"""Enforce case-insensitive uniqueness for active vendors within a tenant."""

from alembic import op

revision = "0003_vendor_name_uniqueness"
down_revision = "0002_vendor_review_workflow"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Fail with a clear message if existing active vendor names collide."""
    op.execute(
        """DO $migration_guard$
        BEGIN
            IF EXISTS (
                SELECT 1
                FROM vendors
                WHERE archived_at IS NULL
                GROUP BY tenant_id, lower(legal_name)
                HAVING count(*) > 1
            ) THEN
                RAISE EXCEPTION
                    'Cannot add active vendor name uniqueness: duplicate legal names exist';
            END IF;
        END
        $migration_guard$"""
    )
    op.execute(
        """CREATE UNIQUE INDEX uq_vendors_tenant_legal_name_active_ci
        ON vendors (tenant_id, lower(legal_name))
        WHERE archived_at IS NULL"""
    )


def downgrade() -> None:
    """Remove the active vendor uniqueness index."""
    op.execute("DROP INDEX uq_vendors_tenant_legal_name_active_ci")
