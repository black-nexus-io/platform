"""Add active memberships and the exact vendor review workflow states."""

from alembic import op

revision = "0002_vendor_review_workflow"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Preserve legacy states for rollback, then enforce the current workflow."""
    op.execute("ALTER TABLE tenant_memberships ADD COLUMN is_active boolean NOT NULL DEFAULT true")
    op.execute(
        """CREATE TABLE review_case_status_migration_backup (
            tenant_id uuid NOT NULL,
            review_case_id uuid NOT NULL,
            original_status varchar(30) NOT NULL,
            upgraded_status varchar(30) NOT NULL,
            CONSTRAINT review_case_status_migration_backup_pkey
                PRIMARY KEY (tenant_id, review_case_id),
            CONSTRAINT fk_review_case_status_migration_backup_case
                FOREIGN KEY (tenant_id, review_case_id)
                REFERENCES review_cases(tenant_id, id) ON DELETE CASCADE
        )"""
    )
    op.execute(
        """INSERT INTO review_case_status_migration_backup
            (tenant_id, review_case_id, original_status, upgraded_status)
        SELECT tenant_id, id, status, CASE status
            WHEN 'draft' THEN 'DRAFT'
            WHEN 'collecting' THEN 'DOCUMENTS_UPLOADED'
            WHEN 'processing' THEN 'PROCESSING'
            WHEN 'in_review' THEN 'IN_REVIEW'
            WHEN 'approved_by_reviewer' THEN 'APPROVED'
            WHEN 'rejected_by_reviewer' THEN 'REJECTED'
            WHEN 'on_hold' THEN 'READY_FOR_REVIEW'
            WHEN 'withdrawn' THEN 'REJECTED'
            ELSE status
        END
        FROM review_cases"""
    )
    op.execute("ALTER TABLE review_cases DROP CONSTRAINT ck_review_case_status")
    op.execute(
        """UPDATE review_cases SET status = CASE status
            WHEN 'draft' THEN 'DRAFT'
            WHEN 'collecting' THEN 'DOCUMENTS_UPLOADED'
            WHEN 'processing' THEN 'PROCESSING'
            WHEN 'in_review' THEN 'IN_REVIEW'
            WHEN 'approved_by_reviewer' THEN 'APPROVED'
            WHEN 'rejected_by_reviewer' THEN 'REJECTED'
            WHEN 'on_hold' THEN 'READY_FOR_REVIEW'
            WHEN 'withdrawn' THEN 'REJECTED'
            ELSE status
        END"""
    )
    op.execute(
        """ALTER TABLE review_cases ADD CONSTRAINT ck_review_case_status CHECK (status IN (
            'DRAFT', 'DOCUMENTS_UPLOADED', 'PROCESSING', 'READY_FOR_REVIEW',
            'IN_REVIEW', 'APPROVED', 'REJECTED', 'DOSSIER_EXPORTED'
        ))"""
    )
    op.execute("ALTER TABLE review_cases ALTER COLUMN status SET DEFAULT 'DRAFT'")


def downgrade() -> None:
    """Restore representable legacy data without silently discarding new state."""
    op.execute(
        """DO $migration_guard$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM review_cases WHERE status = 'DOSSIER_EXPORTED'
            ) THEN
                RAISE EXCEPTION 'Cannot downgrade while DOSSIER_EXPORTED cases exist';
            END IF;
            IF EXISTS (
                SELECT 1 FROM tenant_memberships WHERE is_active IS false
            ) THEN
                RAISE EXCEPTION 'Cannot downgrade while inactive memberships exist';
            END IF;
        END
        $migration_guard$"""
    )
    op.execute("ALTER TABLE review_cases DROP CONSTRAINT ck_review_case_status")
    op.execute(
        """UPDATE review_cases AS current_case
        SET status = backup.original_status
        FROM review_case_status_migration_backup AS backup
        WHERE current_case.tenant_id = backup.tenant_id
          AND current_case.id = backup.review_case_id
          AND current_case.status = backup.upgraded_status"""
    )
    op.execute(
        """UPDATE review_cases SET status = CASE status
            WHEN 'DRAFT' THEN 'draft'
            WHEN 'DOCUMENTS_UPLOADED' THEN 'collecting'
            WHEN 'PROCESSING' THEN 'processing'
            WHEN 'READY_FOR_REVIEW' THEN 'on_hold'
            WHEN 'IN_REVIEW' THEN 'in_review'
            WHEN 'APPROVED' THEN 'approved_by_reviewer'
            WHEN 'REJECTED' THEN 'rejected_by_reviewer'
            ELSE status
        END
        WHERE status IN (
            'DRAFT', 'DOCUMENTS_UPLOADED', 'PROCESSING', 'READY_FOR_REVIEW',
            'IN_REVIEW', 'APPROVED', 'REJECTED'
        )"""
    )
    op.execute(
        """ALTER TABLE review_cases ADD CONSTRAINT ck_review_case_status CHECK (status IN (
            'draft', 'collecting', 'processing', 'in_review',
            'approved_by_reviewer', 'rejected_by_reviewer', 'on_hold', 'withdrawn'
        ))"""
    )
    op.execute("ALTER TABLE review_cases ALTER COLUMN status SET DEFAULT 'draft'")
    op.execute("DROP TABLE review_case_status_migration_backup")
    op.execute("ALTER TABLE tenant_memberships DROP COLUMN is_active")
