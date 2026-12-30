"""Email/password registration and JWT session endpoints."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import get_db

router = APIRouter(prefix="/api/v1/auth", tags=["identity"])


class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=320, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    password: str = Field(min_length=12, max_length=256)
    display_name: str = Field(min_length=1, max_length=200)


class LoginCredentials(BaseModel):
    email: str = Field(min_length=3, max_length=320, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    password: str = Field(min_length=1, max_length=256)


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _password_hash(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"scrypt${_b64(salt)}${_b64(digest)}"


def _verify_password(password: str, stored: str) -> bool:
    try:
        algorithm, salt_text, digest_text = stored.split("$", 2)
        if algorithm != "scrypt":
            return False
        salt = base64.urlsafe_b64decode(salt_text + "=" * (-len(salt_text) % 4))
        expected = base64.urlsafe_b64decode(digest_text + "=" * (-len(digest_text) % 4))
        actual = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def _issue_token(user_id: str, tenant_id: str) -> str:
    secret = os.getenv("JWT_SECRET", "")
    if len(secret) < 32:
        raise HTTPException(
            status_code=503, detail="JWT_SECRET must be configured with at least 32 characters"
        )
    header = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    payload = _b64(
        json.dumps(
            {
                "sub": user_id,
                "tenant_id": tenant_id,
                "iat": int(time.time()),
                "exp": int(time.time()) + 86400,
            },
            separators=(",", ":"),
        ).encode()
    )
    signing = f"{header}.{payload}"
    signature = _b64(hmac.new(secret.encode(), signing.encode(), hashlib.sha256).digest())
    return f"{signing}.{signature}"


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(payload: Credentials, db: Annotated[Session, Depends(get_db)]) -> dict[str, Any]:
    if db.execute(
        text("SELECT 1 FROM users WHERE lower(email)=lower(:email)"), {"email": payload.email}
    ).first():
        raise HTTPException(status_code=409, detail="An account with this email already exists")
    user_id, tenant_id = uuid.uuid4(), uuid.uuid4()
    slug = "tenant-" + uuid.uuid4().hex[:16]
    try:
        db.execute(
            text(
                "INSERT INTO users(id,email,display_name,password_hash) VALUES (:id,:email,:name,:password)"
            ),
            {
                "id": user_id,
                "email": payload.email.lower(),
                "name": payload.display_name,
                "password": _password_hash(payload.password),
            },
        )
        db.execute(
            text("INSERT INTO tenants(id,name,slug) VALUES (:id,:name,:slug)"),
            {"id": tenant_id, "name": payload.display_name + "'s workspace", "slug": slug},
        )
        db.execute(
            text(
                "INSERT INTO tenant_memberships(id,tenant_id,user_id,role,is_active) VALUES (:id,:tenant,:user,'owner',true)"
            ),
            {"id": uuid.uuid4(), "tenant": tenant_id, "user": user_id},
        )
        trial = int(os.getenv("TRIAL_CREDITS", "10000"))
        db.execute(
            text(
                "INSERT INTO credit_balances(tenant_id,user_id,balance_credits) VALUES (:tenant,:user,:credits)"
            ),
            {"tenant": tenant_id, "user": user_id, "credits": trial},
        )
        db.execute(
            text(
                "INSERT INTO credit_transactions(id,tenant_id,user_id,amount_credits,kind,reference) VALUES (:id,:tenant,:user,:amount,'trial','signup')"
            ),
            {"id": uuid.uuid4(), "tenant": tenant_id, "user": user_id, "amount": trial},
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {
        "access_token": _issue_token(str(user_id), str(tenant_id)),
        "token_type": "bearer",
        "expires_in": 86400,
        "user": {
            "id": str(user_id),
            "email": payload.email.lower(),
            "display_name": payload.display_name,
        },
        "tenant_id": str(tenant_id),
        "trial_credits": trial,
    }


@router.post("/login")
def login(payload: LoginCredentials, db: Annotated[Session, Depends(get_db)]) -> dict[str, Any]:
    row = (
        db.execute(
            text("""SELECT u.id,u.email,u.display_name,u.password_hash,tm.tenant_id
        FROM users u JOIN tenant_memberships tm ON tm.user_id=u.id
        WHERE lower(u.email)=lower(:email) AND u.is_active=true AND tm.is_active=true
        ORDER BY tm.created_at LIMIT 1"""),
            {"email": payload.email},
        )
        .mappings()
        .first()
    )
    if (
        row is None
        or not row["password_hash"]
        or not _verify_password(payload.password, row["password_hash"])
    ):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    return {
        "access_token": _issue_token(str(row["id"]), str(row["tenant_id"])),
        "token_type": "bearer",
        "expires_in": 86400,
        "user": {"id": str(row["id"]), "email": row["email"], "display_name": row["display_name"]},
        "tenant_id": str(row["tenant_id"]),
    }
