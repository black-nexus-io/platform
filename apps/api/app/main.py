"""BLACK NEXUS Core Platform API application."""

import hashlib
import os
from collections.abc import Awaitable, Callable
from uuid import UUID

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.responses import Response

from app.auth import VerifiedPrincipal
from app.db import get_engine
from app.platform_routes import router as platform_router

app = FastAPI(title="BLACK NEXUS Core Platform API", version="0.3.0", description="Self-hosted models, autonomous agents and developer API for BLACK NEXUS.")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"], allow_credentials=True,
                   allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
                   allow_headers=["Content-Type", "X-Tenant-ID", "X-Dev-User-ID", "Authorization"])


@app.middleware("http")
async def authenticate_request(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    """Validate hashed nx_ credentials and install a tenant-bound principal."""
    authorization = request.headers.get("Authorization", "")
    if authorization:
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not token.startswith("nx_") or len(token) < 32:
            return JSONResponse(status_code=401, content={"detail": "Invalid Bearer API key"}, headers={"WWW-Authenticate": "Bearer"})
        try:
            with get_engine().begin() as connection:
                row = connection.execute(text("""UPDATE nexus_api_keys SET last_used_at=now()
                    WHERE key_hash=:key_hash AND revoked_at IS NULL
                    RETURNING user_id, tenant_id, id"""), {"key_hash": hashlib.sha256(token.encode()).hexdigest()}).mappings().one_or_none()
        except SQLAlchemyError:
            return JSONResponse(status_code=503, content={"detail": "Authentication store unavailable"})
        if row is None:
            return JSONResponse(status_code=401, content={"detail": "Invalid or revoked API key"}, headers={"WWW-Authenticate": "Bearer"})
        request.state.verified_principal = VerifiedPrincipal(user_id=row["user_id"])
        request.state.api_key_tenant_id = row["tenant_id"]
        request.state.api_key_id = row["id"]
    else:
        dev_auth_enabled = os.getenv("APP_ENV", "development") == "development" and os.getenv("DEV_AUTH_ENABLED", "false").lower() == "true"
        if dev_auth_enabled:
            raw_user_id = request.headers.get("X-Dev-User-ID")
            if raw_user_id:
                try:
                    request.state.verified_principal = VerifiedPrincipal(user_id=UUID(raw_user_id))
                except ValueError:
                    return JSONResponse(status_code=400, content={"detail": "X-Dev-User-ID must be a UUID"})
    return await call_next(request)


app.include_router(platform_router)


@app.get("/health/live", tags=["health"])
def liveness() -> dict[str, str]:
    return {"status": "alive", "service": "black-nexus-core-api"}


@app.get("/health/ready", tags=["health"])
def readiness() -> dict[str, str]:
    try:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
    except (SQLAlchemyError, ValueError) as exc:
        raise HTTPException(status_code=503, detail="PostgreSQL is unavailable") from exc
    return {"status": "ready", "database": "postgresql"}


@app.get("/", include_in_schema=False)
def root() -> dict[str, str]:
    return {"service": "BLACK NEXUS Core Platform", "version": "0.3.0"}
