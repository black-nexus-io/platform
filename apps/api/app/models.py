"""Initial tenant-scoped relational schema for Nexus Dossier Engine."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    """Base class for persisted domain models."""


JsonDocument = JSON().with_variant(JSONB(), "postgresql")


class Tenant(Base):
    __tablename__ = "tenants"
    __table_args__ = (UniqueConstraint("slug", name="uq_tenants_slug"),)
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(String(80), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class User(Base):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(320), nullable=False, unique=True)
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TenantMembership(Base):
    __tablename__ = "tenant_memberships"
    __table_args__ = (
        UniqueConstraint("tenant_id", "user_id", name="uq_membership_tenant_user"),
        CheckConstraint(
            "role IN ('owner', 'admin', 'reviewer', 'viewer')", name="ck_membership_role"
        ),
    )
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="viewer")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Vendor(Base):
    __tablename__ = "vendors"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_vendors_tenant_id"),
        Index("ix_vendors_tenant_name", "tenant_id", "legal_name"),
    )
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    legal_name: Mapped[str] = mapped_column(String(300), nullable=False)
    display_name: Mapped[str | None] = mapped_column(String(300))
    registration_number: Mapped[str | None] = mapped_column(String(100))
    category: Mapped[str | None] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


Index(
    "uq_vendors_tenant_legal_name_active_ci",
    Vendor.tenant_id,
    func.lower(Vendor.legal_name),
    unique=True,
    postgresql_where=Vendor.archived_at.is_(None),
)


class ReviewCase(Base):
    __tablename__ = "review_cases"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "vendor_id"],
            ["vendors.tenant_id", "vendors.id"],
            ondelete="RESTRICT",
            name="fk_review_cases_tenant_vendor",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "prior_case_id"],
            ["review_cases.tenant_id", "review_cases.id"],
            name="fk_review_cases_prior_same_tenant",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_review_cases_tenant_id"),
        CheckConstraint("review_type IN ('onboarding', 'renewal')", name="ck_review_case_type"),
        CheckConstraint(
            "status IN ('DRAFT', 'DOCUMENTS_UPLOADED', 'PROCESSING', "
            "'READY_FOR_REVIEW', 'IN_REVIEW', 'APPROVED', 'REJECTED', "
            "'DOSSIER_EXPORTED')",
            name="ck_review_case_status",
        ),
        Index("ix_review_cases_tenant_vendor", "tenant_id", "vendor_id"),
    )
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    vendor_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    review_type: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="DRAFT", server_default="DRAFT"
    )
    review_date: Mapped[date] = mapped_column(Date, nullable=False)
    review_reason: Mapped[str | None] = mapped_column(Text)
    business_owner: Mapped[str | None] = mapped_column(String(200))
    service_scope: Mapped[str | None] = mapped_column(Text)
    prior_case_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ReviewCaseStatusMigrationBackup(Base):
    """Preserve legacy case states so an untouched upgrade can be reversed."""

    __tablename__ = "review_case_status_migration_backup"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "review_case_id"],
            ["review_cases.tenant_id", "review_cases.id"],
            ondelete="CASCADE",
            name="fk_review_case_status_migration_backup_case",
        ),
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    review_case_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    original_status: Mapped[str] = mapped_column(String(30), nullable=False)
    upgraded_status: Mapped[str] = mapped_column(String(30), nullable=False)


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "review_case_id"],
            ["review_cases.tenant_id", "review_cases.id"],
            ondelete="CASCADE",
            name="fk_documents_tenant_case",
        ),
        Index("uq_documents_tenant_id", "tenant_id", "id", unique=True),
        UniqueConstraint("object_key", name="uq_documents_object_key"),
        CheckConstraint("size_bytes > 0", name="ck_documents_positive_size"),
        CheckConstraint(
            "status IN ('uploaded', 'queued', 'processing', 'processed', 'failed', 'rejected')",
            name="ck_documents_status",
        ),
        Index("ix_documents_tenant_case", "tenant_id", "review_case_id"),
    )
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    review_case_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    original_filename: Mapped[str] = mapped_column(String(512), nullable=False)
    object_key: Mapped[str] = mapped_column(String(1024), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(150), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    checklist_item_key: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="uploaded")
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ProcessingJob(Base):
    __tablename__ = "processing_jobs"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "document_id"],
            ["documents.tenant_id", "documents.id"],
            ondelete="CASCADE",
            name="fk_jobs_tenant_document",
        ),
        UniqueConstraint("tenant_id", "idempotency_key", name="uq_jobs_tenant_idempotency"),
        CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'failed', 'cancelled')",
            name="ck_jobs_status",
        ),
        CheckConstraint("attempts >= 0", name="ck_jobs_attempts"),
    )
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    document_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="queued")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_code: Mapped[str | None] = mapped_column(String(80))
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ChecklistTemplate(Base):
    __tablename__ = "checklist_templates"
    __table_args__ = (
        UniqueConstraint("tenant_id", "template_key", "version", name="uq_checklist_version"),
    )
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    template_key: Mapped[str] = mapped_column(String(100), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    items: Mapped[list[ChecklistItem]] = relationship(
        back_populates="template", cascade="all, delete-orphan"
    )


class ChecklistItem(Base):
    __tablename__ = "checklist_items"
    __table_args__ = (UniqueConstraint("template_id", "item_key", name="uq_checklist_item_key"),)
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    template_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("checklist_templates.id", ondelete="CASCADE"), nullable=False
    )
    item_key: Mapped[str] = mapped_column(String(100), nullable=False)
    label: Mapped[str] = mapped_column(String(240), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    applicability: Mapped[dict[str, Any]] = mapped_column(
        JsonDocument, nullable=False, default=dict
    )
    template: Mapped[ChecklistTemplate] = relationship(back_populates="items")


class AuditEvent(Base):
    __tablename__ = "audit_events"
    __table_args__ = (
        Index("ix_audit_tenant_entity", "tenant_id", "entity_type", "entity_id"),
        Index("ix_audit_tenant_occurred", "tenant_id", "occurred_at"),
    )
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id"))
    entity_type: Mapped[str] = mapped_column(String(80), nullable=False)
    entity_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JsonDocument, nullable=False, default=dict
    )
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class DossierReport(Base):
    """Versioned structured vendor dossier snapshot."""

    __tablename__ = "dossier_reports"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "review_case_id"],
            ["review_cases.tenant_id", "review_cases.id"],
            ondelete="CASCADE",
            name="fk_dossier_reports_tenant_case",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_dossier_reports_tenant_id"),
        UniqueConstraint(
            "tenant_id", "review_case_id", "version", name="uq_dossier_report_version"
        ),
        CheckConstraint("version > 0", name="ck_dossier_report_version"),
        CheckConstraint(
            "status IN ('draft', 'in_review', 'approved')", name="ck_dossier_report_status"
        ),
        Index("ix_dossier_reports_tenant_case", "tenant_id", "review_case_id"),
    )
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    review_case_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    executive_summary: Mapped[str] = mapped_column(Text, nullable=False)
    vendor_profile: Mapped[dict[str, Any]] = mapped_column(
        JsonDocument, nullable=False, default=dict
    )
    assessment: Mapped[dict[str, Any]] = mapped_column(JsonDocument, nullable=False, default=dict)
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DossierFinding(Base):
    """A traceable finding linked to a dossier version and optional source document."""

    __tablename__ = "dossier_findings"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "report_id"],
            ["dossier_reports.tenant_id", "dossier_reports.id"],
            ondelete="CASCADE",
            name="fk_dossier_findings_tenant_report",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "document_id"],
            ["documents.tenant_id", "documents.id"],
            name="fk_dossier_findings_tenant_document",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "source_block_id"],
            ["document_text_blocks.tenant_id", "document_text_blocks.id"],
            name="fk_findings_tenant_source_block",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "secondary_source_block_id"],
            ["document_text_blocks.tenant_id", "document_text_blocks.id"],
            name="fk_findings_tenant_secondary_block",
        ),
        CheckConstraint(
            "finding_type IN ('vendor_fact', 'contradiction', 'missing_item', 'risk_signal')",
            name="ck_finding_type",
        ),
        CheckConstraint("origin IN ('manual', 'model')", name="ck_finding_origin"),
        CheckConstraint(
            "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)",
            name="ck_finding_confidence",
        ),
        CheckConstraint(
            "severity IN ('low', 'medium', 'high', 'critical', 'informational')",
            name="ck_dossier_finding_severity",
        ),
        CheckConstraint(
            "review_status IN ('pending', 'approved', 'rejected')",
            name="ck_dossier_finding_review_status",
        ),
        Index("ix_dossier_findings_tenant_report", "tenant_id", "report_id"),
    )
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    report_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    document_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    severity: Mapped[str] = mapped_column(String(20), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    page_reference: Mapped[str | None] = mapped_column(String(100))
    source_excerpt: Mapped[str | None] = mapped_column(String(2000))
    finding_type: Mapped[str] = mapped_column(String(30), nullable=False, default="risk_signal")
    source_location: Mapped[dict[str, Any] | None] = mapped_column(JsonDocument)
    source_block_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    secondary_source_block_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    secondary_source_location: Mapped[dict[str, Any] | None] = mapped_column(JsonDocument)
    secondary_source_excerpt: Mapped[str | None] = mapped_column(String(2000))
    confidence: Mapped[float | None] = mapped_column(Numeric(4, 3))
    origin: Mapped[str] = mapped_column(String(20), nullable=False, default="manual")
    review_status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DocumentTextBlock(Base):
    """Immutable, tenant-scoped extracted text with a source locator."""

    __tablename__ = "document_text_blocks"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "document_id"],
            ["documents.tenant_id", "documents.id"],
            ondelete="CASCADE",
            name="fk_text_blocks_tenant_document",
        ),
        UniqueConstraint(
            "tenant_id", "document_id", "ordinal", name="uq_text_blocks_tenant_document_ordinal"
        ),
        UniqueConstraint("tenant_id", "id", name="uq_text_blocks_tenant_id"),
        CheckConstraint("ordinal >= 0", name="ck_document_text_block_ordinal"),
        Index("ix_text_blocks_tenant_document", "tenant_id", "document_id"),
    )
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    document_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False)
    text_content: Mapped[str] = mapped_column(Text, nullable=False)
    source_location: Mapped[dict[str, Any]] = mapped_column(JsonDocument, nullable=False)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
