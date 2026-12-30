"""Create a local-only development tenant and user for NEXUS STUDIO."""

import os
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_engine
from app.models import Tenant, TenantMembership, User


def seed_dev_identity() -> None:
    if os.getenv("APP_ENV", "development") != "development":
        raise RuntimeError("Development identity seeding is disabled outside development")
    if os.getenv("DEV_AUTH_ENABLED", "false").lower() != "true":
        raise RuntimeError("Set DEV_AUTH_ENABLED=true to seed the local development identity")
    tenant_id = uuid.UUID(os.getenv("DEV_TENANT_ID", "00000000-0000-4000-8000-000000000001"))
    user_id = uuid.UUID(os.getenv("DEV_USER_ID", "00000000-0000-4000-8000-000000000002"))
    with Session(get_engine()) as db:
        tenant = db.get(Tenant, tenant_id)
        if tenant is None:
            db.add(Tenant(id=tenant_id, name="BLACK NEXUS Local", slug="black-nexus-local"))
        user = db.get(User, user_id)
        if user is None:
            db.add(User(id=user_id, email="local-user@blacknexus.test", display_name="Local Developer"))
        db.flush()
        membership = db.scalar(
            select(TenantMembership).where(
                TenantMembership.tenant_id == tenant_id,
                TenantMembership.user_id == user_id,
            )
        )
        if membership is None:
            db.add(TenantMembership(tenant_id=tenant_id, user_id=user_id, role="owner", is_active=True))
        db.commit()


if __name__ == "__main__":
    seed_dev_identity()
