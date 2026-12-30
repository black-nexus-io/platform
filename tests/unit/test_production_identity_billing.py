"""Unit tests for production identity, credit metering and Whop verification."""

import base64
import hashlib
import hmac
import json
import time
from decimal import Decimal
from uuid import UUID

import pytest

from app.auth import TenantAccess
from app.auth_routes import _password_hash, _verify_password
from app.billing_routes import _verify_whop_webhook
from app.main import _verify_jwt
from app.metering import record_metered_usage

TENANT = UUID("00000000-0000-4000-8000-000000000001")
USER = UUID("00000000-0000-4000-8000-000000000002")
KEY = UUID("00000000-0000-4000-8000-000000000003")


def test_scrypt_password_hash_and_verification() -> None:
    stored = _password_hash("long-secure-password")
    assert stored.startswith("scrypt$")
    assert _verify_password("long-secure-password", stored)
    assert not _verify_password("wrong-password", stored)


def test_jwt_signature_and_expiration(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JWT_SECRET", "a-long-random-secret-value-for-unit-tests")
    from app.auth_routes import _issue_token

    token = _issue_token(str(USER), str(TENANT))
    claims = _verify_jwt(token)
    assert claims["sub"] == str(USER)
    assert claims["tenant_id"] == str(TENANT)
    parts = token.split(".")
    tampered = parts[0] + "." + parts[1] + ".invalid"
    with pytest.raises(ValueError):
        _verify_jwt(tampered)


def test_whop_webhook_verifies_raw_body_and_rejects_stale(monkeypatch: pytest.MonkeyPatch) -> None:
    secret = "ws_test_signing_secret"
    message_id = "msg_test_001"
    timestamp = str(int(time.time()))
    raw = json.dumps(
        {"id": message_id, "type": "payment.succeeded", "data": {"id": "pay_test"}}
    ).encode()
    signed = message_id.encode() + b"." + timestamp.encode() + b"." + raw
    signature = base64.b64encode(
        hmac.new(secret.encode(), signed, hashlib.sha256).digest()
    ).decode()
    event = _verify_whop_webhook(
        raw,
        {
            "webhook-id": message_id,
            "webhook-timestamp": timestamp,
            "webhook-signature": "v1," + signature,
        },
        secret,
    )
    assert event["type"] == "payment.succeeded"
    with pytest.raises(ValueError):
        _verify_whop_webhook(
            raw,
            {
                "webhook-id": message_id,
                "webhook-timestamp": "1",
                "webhook-signature": "v1," + signature,
            },
            secret,
        )


def test_metering_calculates_cost_and_debits_credits() -> None:
    class Result:
        def __init__(self, row: dict[str, object] | None = None, scalar: object = None) -> None:
            self.row = row
            self.scalar = scalar

        def mappings(self) -> "Result":
            return self

        def first(self) -> dict[str, object] | None:
            return self.row

        def scalar_one_or_none(self) -> object:
            return self.scalar

    class FakeDB:
        def __init__(self) -> None:
            self.statements: list[str] = []
            self.params: list[dict[str, object]] = []
            self.committed = False

        def execute(self, statement: object, params: dict[str, object]) -> Result:
            sql = str(statement)
            self.statements.append(sql)
            self.params.append(params)
            if "FROM model_prices" in sql:
                return Result(
                    {
                        "input_usd_per_million": Decimal("0.20"),
                        "output_usd_per_million": Decimal("0.20"),
                    }
                )
            if "UPDATE credit_balances" in sql:
                return Result(scalar=9994)
            return Result()

        def commit(self) -> None:
            self.committed = True

        def rollback(self) -> None:
            pass

    db = FakeDB()
    record_metered_usage(
        db,
        TenantAccess(TENANT, USER, "owner", KEY),
        "/v1/chat/completions",
        "qwen2.5:3b",
        17,
        9,
        321,
    )  # type: ignore[arg-type]
    ledger = db.params[-1]
    assert ledger["cost"] == Decimal("0.0000052")
    assert ledger["credits"] == 6
    assert ledger["tenant"] == TENANT
    assert ledger["input"] == 17 and ledger["output"] == 9
    assert any("UPDATE credit_balances" in sql for sql in db.statements)
    assert db.committed


def test_metering_rejects_when_credit_balance_is_insufficient() -> None:
    from fastapi import HTTPException

    class Result:
        def __init__(self, row: dict[str, object] | None = None, scalar: object = None) -> None:
            self.row = row
            self.scalar = scalar

        def mappings(self) -> "Result":
            return self

        def first(self) -> dict[str, object] | None:
            return self.row

        def scalar_one_or_none(self) -> object:
            return self.scalar

    class EmptyBalanceDB:
        def __init__(self) -> None:
            self.rolled_back = False

        def execute(self, statement: object, params: dict[str, object]) -> Result:
            sql = str(statement)
            if "FROM model_prices" in sql:
                return Result(
                    {
                        "input_usd_per_million": Decimal("0.20"),
                        "output_usd_per_million": Decimal("0.20"),
                    }
                )
            if "UPDATE credit_balances" in sql:
                return Result(scalar=None)
            return Result()

        def rollback(self) -> None:
            self.rolled_back = True

    db = EmptyBalanceDB()
    with pytest.raises(HTTPException) as error:
        record_metered_usage(
            db,
            TenantAccess(TENANT, USER, "owner", KEY),
            "/v1/chat/completions",
            "qwen2.5:3b",
            17,
            9,
            321,
        )  # type: ignore[arg-type]
    assert error.value.status_code == 402
    assert db.rolled_back
