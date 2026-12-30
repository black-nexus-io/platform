"""Persist extracted document blocks and verifiable finding citations."""

from alembic import op

revision = "0005_doc_extract"
down_revision = "0004_dossier_workspace"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""CREATE TABLE document_text_blocks (
        id uuid PRIMARY KEY,
        tenant_id uuid NOT NULL,
        document_id uuid NOT NULL,
        ordinal integer NOT NULL,
        CONSTRAINT ck_document_text_block_ordinal CHECK (ordinal >= 0),
        text_content text NOT NULL,
        source_location jsonb NOT NULL,
        content_sha256 varchar(64) NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT fk_text_blocks_tenant_document FOREIGN KEY (tenant_id, document_id)
            REFERENCES documents(tenant_id, id) ON DELETE CASCADE,
        CONSTRAINT uq_text_blocks_tenant_document_ordinal UNIQUE (tenant_id, document_id, ordinal),
        CONSTRAINT uq_text_blocks_tenant_id UNIQUE (tenant_id, id)
    )""")
    op.execute(
        "CREATE INDEX ix_text_blocks_tenant_document ON document_text_blocks(tenant_id, document_id)"
    )
    op.execute(
        "ALTER TABLE dossier_findings ADD COLUMN finding_type varchar(30) NOT NULL DEFAULT 'risk_signal'"
    )
    op.execute("ALTER TABLE dossier_findings ADD COLUMN source_location jsonb")
    op.execute("ALTER TABLE dossier_findings ADD COLUMN source_block_id uuid")
    op.execute("ALTER TABLE dossier_findings ADD COLUMN secondary_source_block_id uuid")
    op.execute("ALTER TABLE dossier_findings ADD COLUMN secondary_source_location jsonb")
    op.execute("ALTER TABLE dossier_findings ADD COLUMN secondary_source_excerpt varchar(2000)")
    op.execute("ALTER TABLE dossier_findings ADD COLUMN confidence numeric(4,3)")
    op.execute(
        "ALTER TABLE dossier_findings ADD COLUMN origin varchar(20) NOT NULL DEFAULT 'manual'"
    )
    op.execute(
        "ALTER TABLE dossier_findings ADD CONSTRAINT fk_findings_tenant_source_block FOREIGN KEY (tenant_id, source_block_id) REFERENCES document_text_blocks(tenant_id, id)"
    )
    op.execute(
        "ALTER TABLE dossier_findings ADD CONSTRAINT fk_findings_tenant_secondary_block FOREIGN KEY (tenant_id, secondary_source_block_id) REFERENCES document_text_blocks(tenant_id, id)"
    )
    op.execute(
        "ALTER TABLE dossier_findings ADD CONSTRAINT ck_finding_type CHECK (finding_type IN ('vendor_fact','contradiction','missing_item','risk_signal'))"
    )
    op.execute(
        "ALTER TABLE dossier_findings ADD CONSTRAINT ck_finding_confidence CHECK (confidence IS NULL OR (confidence >= 0 AND confidence <= 1))"
    )
    op.execute(
        "ALTER TABLE dossier_findings ADD CONSTRAINT ck_finding_origin CHECK (origin IN ('manual','model'))"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE dossier_findings DROP CONSTRAINT ck_finding_origin")
    op.execute("ALTER TABLE dossier_findings DROP CONSTRAINT ck_finding_confidence")
    op.execute("ALTER TABLE dossier_findings DROP CONSTRAINT ck_finding_type")
    op.execute("ALTER TABLE dossier_findings DROP CONSTRAINT fk_findings_tenant_secondary_block")
    op.execute("ALTER TABLE dossier_findings DROP CONSTRAINT fk_findings_tenant_source_block")
    op.execute("ALTER TABLE dossier_findings DROP COLUMN origin")
    op.execute("ALTER TABLE dossier_findings DROP COLUMN confidence")
    op.execute("ALTER TABLE dossier_findings DROP COLUMN secondary_source_excerpt")
    op.execute("ALTER TABLE dossier_findings DROP COLUMN secondary_source_location")
    op.execute("ALTER TABLE dossier_findings DROP COLUMN secondary_source_block_id")
    op.execute("ALTER TABLE dossier_findings DROP COLUMN source_block_id")
    op.execute("ALTER TABLE dossier_findings DROP COLUMN source_location")
    op.execute("ALTER TABLE dossier_findings DROP COLUMN finding_type")
    op.execute("DROP TABLE document_text_blocks")
