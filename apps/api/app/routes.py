"""Tenant-scoped vendor and review-case CRUD endpoints."""

from datetime import UTC, datetime
from typing import Annotated, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import TenantAccess, get_tenant_access, require_reviewer, require_writer
from app.db import get_db
from app.models import AuditEvent, ReviewCase, Vendor
from app.schemas import (
    ReviewCaseCreate,
    ReviewCaseRead,
    ReviewCaseUpdate,
    VendorCreate,
    VendorRead,
    VendorUpdate,
    WorkflowState,
)

router = APIRouter(prefix="/api/v1")
TenantDependency = Annotated[TenantAccess, Depends(get_tenant_access)]
DatabaseDependency = Annotated[Session, Depends(get_db)]

ALLOWED_TRANSITIONS: dict[WorkflowState, frozenset[WorkflowState]] = {
    WorkflowState.DRAFT: frozenset({WorkflowState.DOCUMENTS_UPLOADED}),
    WorkflowState.DOCUMENTS_UPLOADED: frozenset({WorkflowState.PROCESSING}),
    WorkflowState.PROCESSING: frozenset({WorkflowState.READY_FOR_REVIEW}),
    WorkflowState.READY_FOR_REVIEW: frozenset({WorkflowState.IN_REVIEW}),
    WorkflowState.IN_REVIEW: frozenset({WorkflowState.APPROVED, WorkflowState.REJECTED}),
    WorkflowState.APPROVED: frozenset({WorkflowState.DOSSIER_EXPORTED}),
    WorkflowState.REJECTED: frozenset(),
    WorkflowState.DOSSIER_EXPORTED: frozenset(),
}


def _audit(
    access: TenantAccess,
    entity_type: str,
    entity_id: UUID,
    action: str,
    metadata: dict[str, Any] | None = None,
) -> AuditEvent:
    return AuditEvent(
        id=uuid4(),
        tenant_id=access.tenant_id,
        actor_user_id=access.user_id,
        entity_type=entity_type,
        entity_id=entity_id,
        action=action,
        metadata_json=metadata or {},
    )


def _commit_with_audit(db: Session, event: AuditEvent) -> None:
    """Persist the business mutation and audit event in the same transaction."""
    db.add(event)
    db.commit()


def _ensure_unique_vendor_name(
    db: Session, tenant_id: UUID, legal_name: str, exclude_id: UUID | None = None
) -> None:
    statement = select(Vendor.id).where(
        Vendor.tenant_id == tenant_id,
        func.lower(Vendor.legal_name) == legal_name.lower(),
        Vendor.archived_at.is_(None),
    )
    if exclude_id is not None:
        statement = statement.where(Vendor.id != exclude_id)
    if db.scalar(statement) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An active vendor with this legal name already exists in the tenant",
        )


def _commit_vendor_with_audit(db: Session, event: AuditEvent) -> None:
    try:
        _commit_with_audit(db, event)
    except IntegrityError as exc:
        db.rollback()
        if _constraint_name(exc) == "uq_vendors_tenant_legal_name_active_ci":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An active vendor with this legal name already exists in the tenant",
            ) from exc
        raise


def _not_found(entity: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"{entity} not found",
    )


def _constraint_name(exc: IntegrityError) -> str | None:
    diagnostic = getattr(exc.orig, "diag", None)
    return getattr(diagnostic, "constraint_name", None)


def _vendor(db: Session, tenant_id: UUID, vendor_id: UUID) -> Vendor:
    entity = db.scalar(select(Vendor).where(Vendor.tenant_id == tenant_id, Vendor.id == vendor_id))
    if entity is None:
        raise _not_found("Vendor")
    return entity


def _review_case(db: Session, tenant_id: UUID, case_id: UUID) -> ReviewCase:
    entity = db.scalar(
        select(ReviewCase).where(ReviewCase.tenant_id == tenant_id, ReviewCase.id == case_id)
    )
    if entity is None:
        raise _not_found("Review case")
    return entity


def validate_transition(current: str, requested: WorkflowState) -> None:
    """Require review case state changes to follow the declared workflow."""
    current_state = WorkflowState(current)
    if requested != current_state and requested not in ALLOWED_TRANSITIONS[current_state]:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Invalid review case transition: {current_state} -> {requested}",
        )


def _validate_prior_case(
    db: Session, tenant_id: UUID, vendor_id: UUID, prior_case_id: UUID | None
) -> None:
    if prior_case_id is None:
        return
    prior_case = db.scalar(
        select(ReviewCase).where(
            ReviewCase.tenant_id == tenant_id,
            ReviewCase.vendor_id == vendor_id,
            ReviewCase.id == prior_case_id,
        )
    )
    if prior_case is None:
        raise _not_found("Prior review case")


@router.post("/vendors", response_model=VendorRead, status_code=status.HTTP_201_CREATED)
def create_vendor(
    payload: VendorCreate,
    access: TenantDependency,
    db: DatabaseDependency,
) -> Vendor:
    require_writer(access)
    _ensure_unique_vendor_name(db, access.tenant_id, payload.legal_name)
    entity = Vendor(id=uuid4(), tenant_id=access.tenant_id, **payload.model_dump())
    db.add(entity)
    _commit_vendor_with_audit(db, _audit(access, "vendor", entity.id, "vendor.created"))
    db.refresh(entity)
    return entity


@router.get("/vendors", response_model=list[VendorRead])
def list_vendors(
    access: TenantDependency,
    db: DatabaseDependency,
) -> list[Vendor]:
    return list(
        db.scalars(
            select(Vendor)
            .where(Vendor.tenant_id == access.tenant_id)
            .order_by(Vendor.legal_name, Vendor.id)
        )
    )


@router.get("/vendors/{vendor_id}", response_model=VendorRead)
def get_vendor(
    vendor_id: UUID,
    access: TenantDependency,
    db: DatabaseDependency,
) -> Vendor:
    return _vendor(db, access.tenant_id, vendor_id)


@router.patch("/vendors/{vendor_id}", response_model=VendorRead)
def update_vendor(
    vendor_id: UUID,
    payload: VendorUpdate,
    access: TenantDependency,
    db: DatabaseDependency,
) -> Vendor:
    require_writer(access)
    entity = _vendor(db, access.tenant_id, vendor_id)
    changes = payload.model_dump(exclude_unset=True)
    if "legal_name" in changes:
        _ensure_unique_vendor_name(db, access.tenant_id, changes["legal_name"], entity.id)
    for key, value in changes.items():
        setattr(entity, key, value)
    _commit_vendor_with_audit(
        db,
        _audit(
            access,
            "vendor",
            entity.id,
            "vendor.updated",
            {"changed_fields": sorted(changes)},
        ),
    )
    db.refresh(entity)
    return entity


@router.post("/vendors/{vendor_id}/archive", response_model=VendorRead)
def archive_vendor(
    vendor_id: UUID,
    access: TenantDependency,
    db: DatabaseDependency,
) -> Vendor:
    require_writer(access)
    entity = _vendor(db, access.tenant_id, vendor_id)
    if entity.archived_at is None:
        entity.archived_at = datetime.now(UTC)
        entity.status = "archived"
        _commit_with_audit(db, _audit(access, "vendor", entity.id, "vendor.archived"))
        db.refresh(entity)
    return entity


@router.delete("/vendors/{vendor_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_vendor(
    vendor_id: UUID,
    access: TenantDependency,
    db: DatabaseDependency,
) -> Response:
    require_writer(access)
    entity = _vendor(db, access.tenant_id, vendor_id)
    db.delete(entity)
    try:
        _commit_with_audit(db, _audit(access, "vendor", entity.id, "vendor.deleted"))
    except IntegrityError as exc:
        db.rollback()
        if _constraint_name(exc) != "fk_review_cases_tenant_vendor":
            raise
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Vendor cannot be deleted while review cases reference it",
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/review-cases",
    response_model=ReviewCaseRead,
    status_code=status.HTTP_201_CREATED,
)
def create_review_case(
    payload: ReviewCaseCreate,
    access: TenantDependency,
    db: DatabaseDependency,
) -> ReviewCase:
    require_writer(access)
    _vendor(db, access.tenant_id, payload.vendor_id)
    _validate_prior_case(db, access.tenant_id, payload.vendor_id, payload.prior_case_id)
    entity = ReviewCase(
        id=uuid4(),
        tenant_id=access.tenant_id,
        created_by=access.user_id,
        status=WorkflowState.DRAFT.value,
        **payload.model_dump(),
    )
    db.add(entity)
    _commit_with_audit(db, _audit(access, "review_case", entity.id, "review_case.created"))
    db.refresh(entity)
    return entity


@router.get("/review-cases", response_model=list[ReviewCaseRead])
def list_review_cases(
    access: TenantDependency,
    db: DatabaseDependency,
    vendor_id: Annotated[UUID | None, Query()] = None,
) -> list[ReviewCase]:
    statement = select(ReviewCase).where(ReviewCase.tenant_id == access.tenant_id)
    if vendor_id is not None:
        statement = statement.where(ReviewCase.vendor_id == vendor_id)
    return list(db.scalars(statement.order_by(ReviewCase.created_at, ReviewCase.id)))


@router.get("/review-cases/{case_id}", response_model=ReviewCaseRead)
def get_review_case(
    case_id: UUID,
    access: TenantDependency,
    db: DatabaseDependency,
) -> ReviewCase:
    return _review_case(db, access.tenant_id, case_id)


@router.patch("/review-cases/{case_id}", response_model=ReviewCaseRead)
def update_review_case(
    case_id: UUID,
    payload: ReviewCaseUpdate,
    access: TenantDependency,
    db: DatabaseDependency,
) -> ReviewCase:
    require_writer(access)
    entity = _review_case(db, access.tenant_id, case_id)
    changes = payload.model_dump(exclude_unset=True)
    if "vendor_id" in changes:
        _vendor(db, access.tenant_id, changes["vendor_id"])
    resulting_vendor_id = changes.get("vendor_id", entity.vendor_id)
    if "prior_case_id" in changes or "vendor_id" in changes:
        _validate_prior_case(
            db,
            access.tenant_id,
            resulting_vendor_id,
            changes.get("prior_case_id", entity.prior_case_id),
        )
    requested_state = changes.get("status")
    if requested_state is not None:
        validate_transition(entity.status, requested_state)
        if requested_state in {WorkflowState.APPROVED, WorkflowState.REJECTED}:
            require_reviewer(access)
        changes["status"] = requested_state.value
    for key, value in changes.items():
        setattr(entity, key, value)
    _commit_with_audit(
        db,
        _audit(
            access,
            "review_case",
            entity.id,
            "review_case.updated",
            {"changed_fields": sorted(changes)},
        ),
    )
    db.refresh(entity)
    return entity


@router.delete("/review-cases/{case_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_review_case(
    case_id: UUID,
    access: TenantDependency,
    db: DatabaseDependency,
) -> Response:
    require_writer(access)
    entity = _review_case(db, access.tenant_id, case_id)
    db.delete(entity)
    try:
        _commit_with_audit(db, _audit(access, "review_case", entity.id, "review_case.deleted"))
    except IntegrityError as exc:
        db.rollback()
        if _constraint_name(exc) not in {
            "fk_documents_tenant_case",
            "fk_review_cases_prior_same_tenant",
        }:
            raise
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Review case cannot be deleted while dependent records exist",
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
