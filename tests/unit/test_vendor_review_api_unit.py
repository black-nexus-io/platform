"""Unit tests for the vendor review API contracts."""

from uuid import uuid4

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from app.auth import (
    TenantAccess,
    VerifiedPrincipal,
    get_verified_principal,
    require_reviewer,
)
from app.routes import validate_transition
from app.schemas import ReviewCaseCreate, VendorCreate, VendorUpdate, WorkflowState


def test_workflow_states_are_exact() -> None:
    assert {state.value for state in WorkflowState} == {
        "DRAFT",
        "DOCUMENTS_UPLOADED",
        "PROCESSING",
        "READY_FOR_REVIEW",
        "IN_REVIEW",
        "APPROVED",
        "REJECTED",
        "DOSSIER_EXPORTED",
    }


def test_workflow_transitions_allow_only_next_business_state() -> None:
    allowed = (
        ("DRAFT", WorkflowState.DOCUMENTS_UPLOADED),
        ("DOCUMENTS_UPLOADED", WorkflowState.PROCESSING),
        ("PROCESSING", WorkflowState.READY_FOR_REVIEW),
        ("READY_FOR_REVIEW", WorkflowState.IN_REVIEW),
        ("IN_REVIEW", WorkflowState.APPROVED),
        ("IN_REVIEW", WorkflowState.REJECTED),
        ("APPROVED", WorkflowState.DOSSIER_EXPORTED),
    )
    for current, requested in allowed:
        validate_transition(current, requested)

    for current, requested in (
        ("DRAFT", WorkflowState.APPROVED),
        ("REJECTED", WorkflowState.IN_REVIEW),
        ("DOSSIER_EXPORTED", WorkflowState.APPROVED),
    ):
        with pytest.raises(HTTPException) as exc_info:
            validate_transition(current, requested)
        assert exc_info.value.status_code == 409


def test_only_reviewer_role_can_set_final_disposition() -> None:
    reviewer = TenantAccess(tenant_id=uuid4(), user_id=uuid4(), role="reviewer")
    admin = TenantAccess(tenant_id=uuid4(), user_id=uuid4(), role="admin")
    require_reviewer(reviewer)
    with pytest.raises(HTTPException) as exc_info:
        require_reviewer(admin)
    assert exc_info.value.status_code == 403


def test_vendor_names_are_trimmed_and_blank_names_are_rejected() -> None:
    assert VendorCreate.model_validate({"legal_name": "  Example Vendor  "}).legal_name == (
        "Example Vendor"
    )
    with pytest.raises(ValueError):
        VendorCreate.model_validate({"legal_name": "   "})
    with pytest.raises(ValueError):
        VendorUpdate.model_validate({"legal_name": "   "})


def test_create_payload_rejects_client_tenant_id() -> None:
    with pytest.raises(ValueError):
        ReviewCaseCreate.model_validate(
            {
                "tenant_id": str(uuid4()),
                "vendor_id": str(uuid4()),
                "review_type": "onboarding",
                "review_date": "2026-12-29",
            }
        )


def test_identity_dependency_fails_closed_without_verified_principal() -> None:
    request = Request({"type": "http", "asgi": {"version": "3.0"}, "state": {}})
    with pytest.raises(HTTPException) as exc_info:
        get_verified_principal(request)
    assert exc_info.value.status_code == 401

    principal = VerifiedPrincipal(user_id=uuid4())
    request.state.verified_principal = principal
    assert get_verified_principal(request) is principal
