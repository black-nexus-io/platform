"""Unit coverage for NEXUS API key authentication and usage isolation."""

import hashlib
from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from starlette.requests import Request

from app import main
from app.auth import VerifiedPrincipal, get_tenant_access

TENANT = UUID("00000000-0000-4000-8000-000000000001")
OTHER_TENANT = UUID("00000000-0000-4000-8000-000000000099")
USER = UUID("00000000-0000-4000-8000-000000000002")
KEY_ID = UUID("00000000-0000-4000-8000-000000000003")


class _Result:
    def __init__(self, row: dict[str, object] | None) -> None:
        self.row = row

    def mappings(self) -> "_Result":
        return self

    def one_or_none(self) -> dict[str, object] | None:
        return self.row

    def scalar_one(self) -> int:
        return 1


class _Connection:
    def __init__(self, row: dict[str, object] | None) -> None:
        self.row = row

    def execute(self, statement: object, params: dict[str, object]) -> _Result:
        if "nexus_api_key_rate_limits" in str(statement):
            return _Result(None)
        assert "key_hash" in params
        return _Result(self.row)


class _Engine:
    def __init__(self, row: dict[str, object] | None) -> None:
        self.row = row

    @contextmanager
    def begin(self) -> Iterator[_Connection]:
        yield _Connection(self.row)


def test_valid_bearer_key_authenticates(monkeypatch: pytest.MonkeyPatch) -> None:
    token = "nx_" + "a" * 48
    monkeypatch.setattr(
        main, "get_engine", lambda: _Engine({"user_id": USER, "tenant_id": TENANT, "id": KEY_ID})
    )
    response = TestClient(main.app).get(
        "/health/live", headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 200


def test_invalid_and_revoked_bearer_keys_are_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(main, "get_engine", lambda: _Engine(None))
    client = TestClient(main.app)
    invalid = client.get("/health/live", headers={"Authorization": "Bearer nx_" + "b" * 48})
    malformed = client.get("/health/live", headers={"Authorization": "Basic nx_" + "b" * 48})
    assert invalid.status_code == 401
    assert malformed.status_code == 401


def test_authentication_hashes_raw_key(monkeypatch: pytest.MonkeyPatch) -> None:
    token = "nx_" + "c" * 48
    expected_hash = hashlib.sha256(token.encode()).hexdigest()

    class _HashCheckingConnection(_Connection):
        def execute(self, statement: object, params: dict[str, object]) -> _Result:
            if "nexus_api_key_rate_limits" in str(statement):
                return _Result(None)
            assert params["key_hash"] == expected_hash
            return super().execute(statement, params)

    class _HashCheckingEngine(_Engine):
        @contextmanager
        def begin(self) -> Iterator[_Connection]:
            yield _HashCheckingConnection({"user_id": USER, "tenant_id": TENANT, "id": KEY_ID})

    monkeypatch.setattr(main, "get_engine", lambda: _HashCheckingEngine(None))
    response = TestClient(main.app).get(
        "/health/live", headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 200


def test_tenant_mismatch_is_rejected_before_database_access() -> None:
    request = Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/v1/usage",
            "headers": [(b"x-tenant-id", str(OTHER_TENANT).encode())],
            "query_string": b"",
            "server": ("test", 80),
            "scheme": "http",
            "client": ("test", 1),
            "root_path": "",
        }
    )
    request.state.api_key_tenant_id = TENANT
    request.state.api_key_id = KEY_ID
    with pytest.raises(Exception) as error:
        get_tenant_access(request, VerifiedPrincipal(USER), Session(), OTHER_TENANT)
    assert getattr(error.value, "status_code", None) == 403
