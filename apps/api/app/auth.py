"""Provider-neutral identity and active tenant membership authorization."""

from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header, HTTPException, Request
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
    api_key_id: UUID | None = None


def get_verified_principal(request: Request) -> VerifiedPrincipal:
    principal = getattr(request.state, "verified_principal", None)
    if not isinstance(principal, VerifiedPrincipal):
        raise HTTPException(
            status_code=401,
            detail="A valid Bearer session or API key is required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return principal


def get_tenant_access(
    request: Request,
    principal: Annotated[VerifiedPrincipal, Depends(get_verified_principal)],
    db: Annotated[Session, Depends(get_db)],
    tenant_id: Annotated[UUID | None, Header(alias="X-Tenant-ID")] = None,
) -> TenantAccess:
    key_tenant = getattr(request.state, "api_key_tenant_id", None)
    jwt_tenant = getattr(request.state, "jwt_tenant_id", None)
    key_id = getattr(request.state, "api_key_id", None)
    effective_tenant = key_tenant or jwt_tenant or tenant_id
    if effective_tenant is None or (key_tenant is not None and tenant_id not in (None, key_tenant)):
        raise HTTPException(
            status_code=403, detail="Credential is not authorized for the requested tenant"
        )
    if jwt_tenant is not None and tenant_id not in (None, jwt_tenant):
        raise HTTPException(
            status_code=403, detail="Session is not authorized for the requested tenant"
        )
    role = db.scalar(
        select(TenantMembership.role)
        .join(User, User.id == TenantMembership.user_id)
        .where(
            TenantMembership.tenant_id == effective_tenant,
            TenantMembership.user_id == principal.user_id,
            TenantMembership.is_active.is_(True),
            User.is_active.is_(True),
        )
    )
    if role is None:
        raise HTTPException(status_code=403, detail="No active membership for this tenant")
    return TenantAccess(
        tenant_id=effective_tenant, user_id=principal.user_id, role=role, api_key_id=key_id
    )


def require_writer(access: TenantAccess) -> None:
    if access.role not in {"owner", "admin", "reviewer"}:
        raise HTTPException(status_code=403, detail="Tenant membership is read-only")
