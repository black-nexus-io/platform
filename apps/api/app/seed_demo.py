"""Create a deterministic local-only demo tenant and reviewer identity."""

from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_engine
from app.models import Tenant, TenantMembership, User

DEMO_TENANT_ID = UUID("00000000-0000-4000-8000-000000000001")
DEMO_USER_ID = UUID("00000000-0000-4000-8000-000000000002")


def seed_demo_identity() -> None:
    settings = get_settings()
    if settings.environment != "development" or not settings.dev_auth_enabled:
        raise SystemExit("Demo identity seeding is restricted to enabled development mode.")

    with Session(get_engine()) as session:
        if session.get(Tenant, DEMO_TENANT_ID) is None:
            session.add(
                Tenant(
                    id=DEMO_TENANT_ID, name="Black Nexus Local Demo", slug="black-nexus-local-demo"
                )
            )
        if session.get(User, DEMO_USER_ID) is None:
            session.add(
                User(
                    id=DEMO_USER_ID,
                    email="reviewer@blacknexus.local",
                    display_name="Local Demo Reviewer",
                    is_active=True,
                )
            )
        membership = session.scalar(
            select(TenantMembership).where(
                TenantMembership.tenant_id == DEMO_TENANT_ID,
                TenantMembership.user_id == DEMO_USER_ID,
            )
        )
        if membership is None:
            session.add(
                TenantMembership(
                    id=uuid4(),
                    tenant_id=DEMO_TENANT_ID,
                    user_id=DEMO_USER_ID,
                    role="reviewer",
                    is_active=True,
                )
            )
        session.commit()

    print(f"Local demo tenant: {DEMO_TENANT_ID}")
    print(f"Local demo reviewer: {DEMO_USER_ID}")


if __name__ == "__main__":
    seed_demo_identity()
