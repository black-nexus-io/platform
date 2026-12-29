from typing import NoReturn

import pytest
from fastapi.testclient import TestClient

from app.main import app


def test_liveness_does_not_require_database() -> None:
    response = TestClient(app).get("/health/live")
    assert response.status_code == 200
    assert response.json()["status"] == "alive"


def test_readiness_fails_closed_without_database_configuration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app import main

    def unavailable_engine() -> NoReturn:
        raise ValueError("DATABASE_URL is required")

    monkeypatch.setattr(main, "get_engine", unavailable_engine)
    response = TestClient(app).get("/health/ready")
    assert response.status_code == 503
    assert response.json()["detail"] == "PostgreSQL is unavailable"
