from fastapi import FastAPI, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.config import get_settings
from app.db import get_engine
from app.routes import router as vendor_review_router

app = FastAPI(
    title="Nexus Dossier Engine API",
    version="0.1.0",
    description="Vendor review workflow API for Black Nexus.",
)
app.include_router(vendor_review_router)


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
