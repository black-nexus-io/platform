"""Validated request and response schemas for vendor review APIs."""

from datetime import date, datetime
from enum import StrEnum
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, field_validator


class WorkflowState(StrEnum):
    """The complete set of persisted review case states."""

    DRAFT = "DRAFT"
    DOCUMENTS_UPLOADED = "DOCUMENTS_UPLOADED"
    PROCESSING = "PROCESSING"
    READY_FOR_REVIEW = "READY_FOR_REVIEW"
    IN_REVIEW = "IN_REVIEW"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    DOSSIER_EXPORTED = "DOSSIER_EXPORTED"


class InputModel(BaseModel):
    """Base for API inputs, rejecting unknown fields such as tenant_id."""

    model_config = ConfigDict(extra="forbid")


class VendorCreate(InputModel):
    legal_name: str
    display_name: str | None = None
    registration_number: str | None = None
    category: str | None = None
    description: str | None = None

    @field_validator("legal_name")
    @classmethod
    def legal_name_cannot_be_blank(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("legal_name cannot be blank")
        return normalized


class VendorUpdate(InputModel):
    legal_name: str | None = None
    display_name: str | None = None
    registration_number: str | None = None
    category: str | None = None
    description: str | None = None

    @field_validator("legal_name")
    @classmethod
    def legal_name_cannot_be_null_or_blank(cls, value: str | None) -> str | None:
        if value is None:
            raise ValueError("legal_name cannot be null")
        normalized = value.strip()
        if not normalized:
            raise ValueError("legal_name cannot be blank")
        return normalized


class VendorRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    legal_name: str
    display_name: str | None
    registration_number: str | None
    category: str | None
    description: str | None
    status: str
    created_at: datetime
    updated_at: datetime
    archived_at: datetime | None


class ReviewCaseCreate(InputModel):
    vendor_id: UUID
    review_type: Literal["onboarding", "renewal"]
    review_date: date
    review_reason: str | None = None
    business_owner: str | None = None
    service_scope: str | None = None
    prior_case_id: UUID | None = None


class ReviewCaseUpdate(InputModel):
    vendor_id: UUID | None = None
    review_type: Literal["onboarding", "renewal"] | None = None
    review_date: date | None = None
    review_reason: str | None = None
    business_owner: str | None = None
    service_scope: str | None = None
    prior_case_id: UUID | None = None
    status: WorkflowState | None = None

    @field_validator("vendor_id", "review_type", "review_date", "status")
    @classmethod
    def required_fields_cannot_be_null(cls, value: object) -> object:
        if value is None:
            raise ValueError("field cannot be null")
        return value


class ReviewCaseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    vendor_id: UUID
    review_type: Literal["onboarding", "renewal"]
    status: WorkflowState
    review_date: date
    review_reason: str | None
    business_owner: str | None
    service_scope: str | None
    prior_case_id: UUID | None
    created_by: UUID | None
    created_at: datetime
    updated_at: datetime
