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
from app.config import get_settings
from app.db import get_engine
from app.document_routes import router as document_router
from app.processing_routes import router as processing_router
from app.routes import router as vendor_review_router

app = FastAPI(
    title="Nexus Dossier Engine API",
    version="0.1.0",
    description="Vendor review workflow API for Black Nexus.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-Tenant-ID", "X-Dev-User-ID", "Authorization"],
)


@app.middleware("http")
async def local_development_identity(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Install a test principal only when explicitly enabled in local development."""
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
                    status_code=400,
                    content={"detail": "X-Dev-User-ID must be a UUID"},
                )
    return await call_next(request)


app.include_router(vendor_review_router)
app.include_router(document_router)
app.include_router(processing_router)


@app.get("/health/live", tags=["health"])
def liveness() -> dict[str, str]:
    return {"status": "alive", "service": "nexus-dossier-engine-api"}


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
    return {"service": get_settings().app_name, "version": "0.1.0"}
