"""PostgreSQL integration coverage for NEXUS API identity and usage ledger."""

import hashlib
import os
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

from app import main
from app.auth import TenantAccess
from app.db import get_db
from app.models import NexusApiKey, NexusUsageLedger, Tenant, TenantMembership, User
from app.platform_routes import _record_usage

DATABASE_URL = os.getenv("DATABASE_URL")
RUN_POSTGRES_INTEGRATION = os.getenv("RUN_POSTGRES_INTEGRATION") == "1"
pytestmark = pytest.mark.skipif(
    not RUN_POSTGRES_INTEGRATION or not DATABASE_URL,
    reason="Requires the PostgreSQL service started by Docker Compose in CI",
)


def test_postgres_bearer_tenant_isolation_and_usage_ledger(monkeypatch: pytest.MonkeyPatch) -> None:
    assert DATABASE_URL is not None
    engine = create_engine(DATABASE_URL)
    tenant_id, other_tenant_id, user_id, key_id = (
        uuid.uuid4(),
        uuid.uuid4(),
        uuid.uuid4(),
        uuid.uuid4(),
    )
    token = "nx_" + uuid.uuid4().hex + uuid.uuid4().hex
    try:
        with Session(engine) as session:
            tenant = Tenant(
                id=tenant_id, name="Integration tenant", slug=f"integration-{tenant_id.hex}"
            )
            other = Tenant(
                id=other_tenant_id, name="Other tenant", slug=f"other-{other_tenant_id.hex}"
            )
            user = User(
                id=user_id,
                email=f"{user_id.hex}@integration.invalid",
                display_name="Integration user",
            )
            session.add_all([tenant, other, user])
            session.flush()
            session.add(
                TenantMembership(tenant_id=tenant_id, user_id=user_id, role="owner", is_active=True)
            )
            session.add(
                NexusApiKey(
                    id=key_id,
                    tenant_id=tenant_id,
                    user_id=user_id,
                    name="integration",
                    key_prefix=token[:12],
                    key_hash=hashlib.sha256(token.encode()).hexdigest(),
                )
            )
            session.flush()
            session.execute(
                text("""INSERT INTO model_prices(model,input_usd_per_million,output_usd_per_million,active)
                VALUES ('qwen2.5:3b',0.20,0.20,true) ON CONFLICT (model) DO UPDATE SET active=true""")
            )
            session.execute(
                text("""INSERT INTO credit_balances(tenant_id,user_id,balance_credits)
                VALUES (:tenant,:user,1000)"""),
                {"tenant": tenant_id, "user": user_id},
            )
            access = TenantAccess(tenant_id, user_id, "owner", key_id)
            _record_usage(session, access, "/v1/chat/completions", "Nexus 1 Pulse", 31, 12, 456)
            row = session.scalar(
                select(NexusUsageLedger).where(NexusUsageLedger.api_key_id == key_id)
            )
            assert row is not None
            assert (
                row.tenant_id,
                row.user_id,
                row.model,
                row.input_tokens,
                row.output_tokens,
                row.duration_ms,
            ) == (tenant_id, user_id, "Nexus 1 Pulse", 31, 12, 456)

        monkeypatch.setattr(main, "get_engine", lambda: engine)

        def override_db() -> Iterator[Session]:
            with Session(engine) as session:
                yield session

        main.app.dependency_overrides[get_db] = override_db
        client = TestClient(main.app)
        headers = {"Authorization": f"Bearer {token}"}
        assert client.get("/v1/usage", headers=headers).status_code == 200
        with Session(engine) as session:
            session.execute(
                text(
                    "UPDATE credit_balances SET balance_credits=0 WHERE tenant_id=:tenant AND user_id=:user"
                ),
                {"tenant": tenant_id, "user": user_id},
            )
            session.commit()
        insufficient = client.post(
            "/v1/chat/completions",
            headers=headers,
            json={
                "model": "Nexus 1 Pulse",
                "messages": [{"role": "user", "content": "must not execute"}],
            },
        )
        assert insufficient.status_code == 402
        assert (
            client.get(
                "/v1/usage", headers={**headers, "X-Tenant-ID": str(other_tenant_id)}
            ).status_code
            == 403
        )
        with Session(engine) as session:
            key = session.get(NexusApiKey, key_id)
            assert key is not None
            key.revoked_at = datetime.now(UTC)
            session.commit()
        assert client.get("/v1/usage", headers=headers).status_code == 401
    finally:
        main.app.dependency_overrides.pop(get_db, None)
        with engine.begin() as connection:
            connection.exec_driver_sql(
                "DELETE FROM tenants WHERE id IN (%s, %s)", (tenant_id, other_tenant_id)
            )
            connection.exec_driver_sql("DELETE FROM users WHERE id = %s", (user_id,))
        engine.dispose()
