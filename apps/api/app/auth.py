"""Provider-neutral identity and active tenant membership authorization."""

from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import TenantMembership, User


@dataclass(frozen=True)
class VerifiedPrincipal:
    """An identity established by trusted authentication middleware."""

    user_id: UUID


@dataclass(frozen=True)
class TenantAccess:
    """A verified user authorized for an active tenant membership."""

    tenant_id: UUID
    user_id: UUID
    role: str


def get_verified_principal(request: Request) -> VerifiedPrincipal:
    """Require middleware to install a verified provider-neutral principal."""
    principal = getattr(request.state, "verified_principal", None)
    if not isinstance(principal, VerifiedPrincipal):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="A verified principal is required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return principal


def get_tenant_access(
    tenant_id: Annotated[UUID, Header(alias="X-Tenant-ID")],
    principal: Annotated[VerifiedPrincipal, Depends(get_verified_principal)],
    db: Annotated[Session, Depends(get_db)],
) -> TenantAccess:
    """Authorize the requested tenant against the user's active membership."""
    role = db.scalar(
        select(TenantMembership.role)
        .join(User, User.id == TenantMembership.user_id)
        .where(
            TenantMembership.tenant_id == tenant_id,
            TenantMembership.user_id == principal.user_id,
            TenantMembership.is_active.is_(True),
            User.is_active.is_(True),
        )
    )
    if role is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No active membership for this tenant",
        )
    return TenantAccess(tenant_id=tenant_id, user_id=principal.user_id, role=role)


def require_writer(access: TenantAccess) -> None:
    """Reject read-only tenant members from business mutations."""
    if access.role not in {"owner", "admin", "reviewer"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tenant membership is read-only",
        )


def require_reviewer(access: TenantAccess) -> None:
    """Limit final vendor dispositions to designated tenant reviewers."""
    if access.role != "reviewer":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only tenant reviewers may approve or reject review cases",
        )
