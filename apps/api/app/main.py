"""BLACK NEXUS Core Platform API application."""

import base64
import hashlib
import hmac
import json
import os
import time
from collections.abc import Awaitable, Callable
from uuid import UUID

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.responses import Response

from app.auth import VerifiedPrincipal
from app.auth_routes import router as auth_router
from app.billing_routes import router as billing_router
from app.knowledge_routes import router as knowledge_router
from app.db import get_engine
from app.platform_routes import router as platform_router
from app.sessions_routes import router as sessions_router
from app.workspace_routes import router as workspace_router

load_dotenv(override=True)

app = FastAPI(
    title="BLACK NEXUS Core Platform API",
    version="0.4.0",
    description="Self-hosted models, autonomous agents and developer API for BLACK NEXUS.",
)
cors_origins = [
    origin.strip().rstrip("/")
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000",
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
    allow_headers=[
        "Content-Type",
        "X-Tenant-ID",
        "X-Dev-User-ID",
        "Authorization",
        "Webhook-Id",
        "Webhook-Timestamp",
        "Webhook-Signature",
        "X-Nexus-Zero-Trace",
    ],
)


def _verify_jwt(token: str) -> dict[str, object]:
    secret = os.getenv("JWT_SECRET", "")
    if len(secret) < 32:
        raise ValueError("JWT secret is not configured")
    parts = token.split(".")
    if len(parts) != 3:
        raise ValueError("Malformed token")
    signing = ".".join(parts[:2])
    expected = (
        base64.urlsafe_b64encode(
            hmac.new(secret.encode(), signing.encode(), hashlib.sha256).digest()
        )
        .rstrip(b"=")
        .decode()
    )
    if not hmac.compare_digest(expected, parts[2]):
        raise ValueError("Invalid token signature")
    payload_text = parts[1] + "=" * (-len(parts[1]) % 4)
    payload = json.loads(base64.urlsafe_b64decode(payload_text))
    if not isinstance(payload, dict) or int(payload.get("exp", 0)) <= int(time.time()):
        raise ValueError("Expired token")
    UUID(str(payload["sub"]))
    UUID(str(payload["tenant_id"]))
    return payload


@app.middleware("http")
async def authenticate_request(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    authorization = request.headers.get("Authorization", "")
    if authorization:
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not token:
            return JSONResponse(
                status_code=401,
                content={"detail": "Invalid Bearer credential"},
                headers={"WWW-Authenticate": "Bearer"},
            )
        if token.startswith("nx_"):
            if len(token) < 32:
                return JSONResponse(
                    status_code=401,
                    content={"detail": "Invalid Bearer API key"},
                    headers={"WWW-Authenticate": "Bearer"},
                )
            try:
                with get_engine().begin() as connection:
                    row = (
                        connection.execute(
                            text("""UPDATE nexus_api_keys SET last_used_at=now()
                        WHERE key_hash=:key_hash AND revoked_at IS NULL
                        RETURNING user_id, tenant_id, id"""),
                            {"key_hash": hashlib.sha256(token.encode()).hexdigest()},
                        )
                        .mappings()
                        .one_or_none()
                    )
            except SQLAlchemyError:
                return JSONResponse(
                    status_code=503, content={"detail": "Authentication store unavailable"}
                )
            if row is None:
                return JSONResponse(
                    status_code=401,
                    content={"detail": "Invalid or revoked API key"},
                    headers={"WWW-Authenticate": "Bearer"},
                )
            try:
                with get_engine().begin() as connection:
                    count = connection.execute(
                        text("""INSERT INTO nexus_api_key_rate_limits(api_key_id,window_started_at,request_count)
                        VALUES (:id,date_trunc('minute',now()),1)
                        ON CONFLICT (api_key_id) DO UPDATE SET
                        request_count=CASE WHEN nexus_api_key_rate_limits.window_started_at=date_trunc('minute',now())
                            THEN nexus_api_key_rate_limits.request_count+1 ELSE 1 END,
                        window_started_at=date_trunc('minute',now())
                        RETURNING request_count"""),
                        {"id": row["id"]},
                    ).scalar_one()
                if int(count) > int(os.getenv("API_KEY_RATE_LIMIT_PER_MINUTE", "60")):
                    return JSONResponse(
                        status_code=429, content={"detail": "API key rate limit exceeded"}
                    )
            except SQLAlchemyError:
                return JSONResponse(
                    status_code=503, content={"detail": "Rate limit store unavailable"}
                )
            request.state.verified_principal = VerifiedPrincipal(user_id=row["user_id"])
            request.state.api_key_tenant_id = row["tenant_id"]
            request.state.api_key_id = row["id"]
        else:
            try:
                claims = _verify_jwt(token)
                request.state.verified_principal = VerifiedPrincipal(
                    user_id=UUID(str(claims["sub"]))
                )
                request.state.jwt_tenant_id = UUID(str(claims["tenant_id"]))
            except (ValueError, KeyError, TypeError, json.JSONDecodeError):
                return JSONResponse(
                    status_code=401,
                    content={"detail": "Invalid or expired session"},
                    headers={"WWW-Authenticate": "Bearer"},
                )
    else:
        dev_auth_enabled = (
            os.getenv("APP_ENV", "development") == "development"
            and os.getenv("DEV_AUTH_ENABLED", "false").lower() == "true"
        )
        if dev_auth_enabled:
            raw_user_id = request.headers.get("X-Dev-User-ID")
            if raw_user_id:
                try:
                    request.state.verified_principal = VerifiedPrincipal(user_id=UUID(raw_user_id))
                except ValueError:
                    return JSONResponse(
                        status_code=400, content={"detail": "X-Dev-User-ID must be a UUID"}
                    )
    return await call_next(request)


app.include_router(auth_router)
app.include_router(billing_router)
app.include_router(knowledge_router)
app.include_router(platform_router)
app.include_router(workspace_router)
app.include_router(sessions_router)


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
    return {"service": "BLACK NEXUS Core Platform", "version": "0.4.0"}
