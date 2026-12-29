"""Initial tenant, vendor review, document, checklist and audit schema."""

from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None

DDL = (
    "CREATE EXTENSION IF NOT EXISTS vector",
    """CREATE TABLE tenants (
        id uuid PRIMARY KEY,
        name varchar(200) NOT NULL,
        slug varchar(80) NOT NULL CONSTRAINT uq_tenants_slug UNIQUE,
        created_at timestamptz NOT NULL DEFAULT now()
    )""",
    """CREATE TABLE users (
        id uuid PRIMARY KEY,
        email varchar(320) NOT NULL UNIQUE,
        display_name varchar(200) NOT NULL,
        is_active boolean NOT NULL DEFAULT true,
        created_at timestamptz NOT NULL DEFAULT now()
    )""",
    """CREATE TABLE tenant_memberships (
        id uuid PRIMARY KEY,
        tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
        user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        role varchar(20) NOT NULL DEFAULT 'viewer',
        created_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT uq_membership_tenant_user UNIQUE (tenant_id, user_id),
        CONSTRAINT ck_membership_role
            CHECK (role IN ('owner', 'admin', 'reviewer', 'viewer'))
    )""",
    """CREATE TABLE vendors (
        id uuid PRIMARY KEY,
        tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
        legal_name varchar(300) NOT NULL,
        display_name varchar(300),
        registration_number varchar(100),
        category varchar(120),
        description text,
        status varchar(20) NOT NULL DEFAULT 'active',
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        archived_at timestamptz,
        CONSTRAINT uq_vendors_tenant_id UNIQUE (tenant_id, id)
    )""",
    "CREATE INDEX ix_vendors_tenant_name ON vendors(tenant_id, legal_name)",
    """CREATE TABLE review_cases (
        id uuid PRIMARY KEY,
        tenant_id uuid NOT NULL,
        vendor_id uuid NOT NULL,
        review_type varchar(20) NOT NULL,
        status varchar(30) NOT NULL DEFAULT 'draft',
        review_date date NOT NULL,
        review_reason text,
        business_owner varchar(200),
        service_scope text,
        prior_case_id uuid,
        created_by uuid REFERENCES users(id),
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT fk_review_cases_tenant_vendor
            FOREIGN KEY (tenant_id, vendor_id)
            REFERENCES vendors(tenant_id, id) ON DELETE RESTRICT,
        CONSTRAINT fk_review_cases_prior_same_tenant
            FOREIGN KEY (tenant_id, prior_case_id)
            REFERENCES review_cases(tenant_id, id),
        CONSTRAINT uq_review_cases_tenant_id UNIQUE (tenant_id, id),
        CONSTRAINT ck_review_case_type
            CHECK (review_type IN ('onboarding', 'renewal')),
        CONSTRAINT ck_review_case_status CHECK (status IN (
            'draft', 'collecting', 'processing', 'in_review',
            'approved_by_reviewer', 'rejected_by_reviewer', 'on_hold', 'withdrawn'
        ))
    )""",
    "CREATE INDEX ix_review_cases_tenant_vendor ON review_cases(tenant_id, vendor_id)",
    """CREATE TABLE documents (
        id uuid PRIMARY KEY,
        tenant_id uuid NOT NULL,
        review_case_id uuid NOT NULL,
        original_filename varchar(512) NOT NULL,
        object_key varchar(1024) NOT NULL,
        mime_type varchar(150) NOT NULL,
        size_bytes integer NOT NULL,
        sha256 varchar(64) NOT NULL,
        status varchar(20) NOT NULL DEFAULT 'uploaded',
        uploaded_by uuid REFERENCES users(id),
        created_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT fk_documents_tenant_case
            FOREIGN KEY (tenant_id, review_case_id)
            REFERENCES review_cases(tenant_id, id) ON DELETE CASCADE,
        CONSTRAINT uq_documents_object_key UNIQUE (object_key),
        CONSTRAINT ck_documents_positive_size CHECK (size_bytes > 0),
        CONSTRAINT ck_documents_status CHECK (status IN (
            'uploaded', 'queued', 'processing', 'processed', 'failed', 'rejected'
        ))
    )""",
    "CREATE UNIQUE INDEX uq_documents_tenant_id ON documents(tenant_id, id)",
    "CREATE INDEX ix_documents_tenant_case ON documents(tenant_id, review_case_id)",
    """CREATE TABLE processing_jobs (
        id uuid PRIMARY KEY,
        tenant_id uuid NOT NULL,
        document_id uuid NOT NULL,
        idempotency_key varchar(160) NOT NULL,
        status varchar(20) NOT NULL DEFAULT 'queued',
        attempts integer NOT NULL DEFAULT 0,
        error_code varchar(80),
        error_message text,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT fk_jobs_tenant_document
            FOREIGN KEY (tenant_id, document_id)
            REFERENCES documents(tenant_id, id) ON DELETE CASCADE,
        CONSTRAINT uq_jobs_tenant_idempotency
            UNIQUE (tenant_id, idempotency_key),
        CONSTRAINT ck_jobs_status CHECK (status IN (
            'queued', 'running', 'succeeded', 'failed', 'cancelled'
        )),
        CONSTRAINT ck_jobs_attempts CHECK (attempts >= 0)
    )""",
    """CREATE TABLE checklist_templates (
        id uuid PRIMARY KEY,
        tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
        template_key varchar(100) NOT NULL,
        name varchar(200) NOT NULL,
        version integer NOT NULL DEFAULT 1,
        is_active boolean NOT NULL DEFAULT true,
        created_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT uq_checklist_version UNIQUE (tenant_id, template_key, version)
    )""",
    """CREATE TABLE checklist_items (
        id uuid PRIMARY KEY,
        template_id uuid NOT NULL REFERENCES checklist_templates(id) ON DELETE CASCADE,
        item_key varchar(100) NOT NULL,
        label varchar(240) NOT NULL,
        description text,
        required boolean NOT NULL DEFAULT true,
        applicability jsonb NOT NULL DEFAULT '{}'::jsonb,
        CONSTRAINT uq_checklist_item_key UNIQUE (template_id, item_key)
    )""",
    """CREATE TABLE audit_events (
        id uuid PRIMARY KEY,
        tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
        actor_user_id uuid REFERENCES users(id),
        entity_type varchar(80) NOT NULL,
        entity_id uuid NOT NULL,
        action varchar(100) NOT NULL,
        metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
        occurred_at timestamptz NOT NULL DEFAULT now()
    )""",
    "CREATE INDEX ix_audit_tenant_entity ON audit_events(tenant_id, entity_type, entity_id)",
    "CREATE INDEX ix_audit_tenant_occurred ON audit_events(tenant_id, occurred_at)",
)

DROP_TABLES = (
    "audit_events",
    "checklist_items",
    "checklist_templates",
    "processing_jobs",
    "documents",
    "review_cases",
    "vendors",
    "tenant_memberships",
    "users",
    "tenants",
)


def upgrade() -> None:
    """Create the initial PostgreSQL schema and enable pgvector."""
    for statement in DDL:
        op.execute(statement)


def downgrade() -> None:
    """Drop application tables while leaving the shared pgvector extension."""
    for table_name in DROP_TABLES:
        op.execute(f"DROP TABLE IF EXISTS {table_name}")
