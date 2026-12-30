"""Add versioned dossier reports and evidence-backed findings."""

from alembic import op

revision = "0004_dossier_workspace"
down_revision = "0003_vendor_name_uniqueness"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE documents ADD COLUMN checklist_item_key varchar(100)")
    op.execute("""CREATE TABLE dossier_reports (
        id uuid PRIMARY KEY,
        tenant_id uuid NOT NULL,
        review_case_id uuid NOT NULL,
        version integer NOT NULL,
        status varchar(20) NOT NULL DEFAULT 'draft',
        executive_summary text NOT NULL,
        vendor_profile jsonb NOT NULL DEFAULT '{}'::jsonb,
        assessment jsonb NOT NULL DEFAULT '{}'::jsonb,
        created_by uuid REFERENCES users(id),
        created_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT fk_dossier_reports_tenant_case
            FOREIGN KEY (tenant_id, review_case_id)
            REFERENCES review_cases(tenant_id, id) ON DELETE CASCADE,
        CONSTRAINT uq_dossier_reports_tenant_id UNIQUE (tenant_id, id),
        CONSTRAINT uq_dossier_report_version UNIQUE (tenant_id, review_case_id, version),
        CONSTRAINT ck_dossier_report_version CHECK (version > 0),
        CONSTRAINT ck_dossier_report_status CHECK (status IN ('draft', 'in_review', 'approved'))
    )""")
    op.execute("""CREATE TABLE dossier_findings (
        id uuid PRIMARY KEY,
        tenant_id uuid NOT NULL,
        report_id uuid NOT NULL,
        document_id uuid,
        title varchar(300) NOT NULL,
        severity varchar(20) NOT NULL,
        description text NOT NULL,
        page_reference varchar(100),
        source_excerpt varchar(2000),
        review_status varchar(20) NOT NULL DEFAULT 'pending',
        reviewed_by uuid REFERENCES users(id),
        created_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT fk_dossier_findings_tenant_report
            FOREIGN KEY (tenant_id, report_id)
            REFERENCES dossier_reports(tenant_id, id) ON DELETE CASCADE,
        CONSTRAINT fk_dossier_findings_tenant_document
            FOREIGN KEY (tenant_id, document_id)
            REFERENCES documents(tenant_id, id),
        CONSTRAINT ck_dossier_finding_severity
            CHECK (severity IN ('low', 'medium', 'high', 'critical', 'informational')),
        CONSTRAINT ck_dossier_finding_review_status
            CHECK (review_status IN ('pending', 'approved', 'rejected'))
    )""")
    op.execute(
        "CREATE INDEX ix_dossier_reports_tenant_case ON dossier_reports(tenant_id, review_case_id)"
    )
    op.execute(
        "CREATE INDEX ix_dossier_findings_tenant_report ON dossier_findings(tenant_id, report_id)"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS dossier_findings")
    op.execute("DROP TABLE IF EXISTS dossier_reports")
    op.execute("ALTER TABLE documents DROP COLUMN checklist_item_key")
