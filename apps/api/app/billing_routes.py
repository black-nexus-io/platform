from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.auth import TenantAccess, get_tenant_access
from app.db import get_db

router = APIRouter(prefix="/api/v1/billing", tags=["billing"])


def _verify_whop_webhook(raw: bytes, headers: dict[str, str], secret: str) -> dict[str, Any]:
    message_id = headers.get("webhook-id", "")
    timestamp = headers.get("webhook-timestamp", "")
    signatures = headers.get("webhook-signature", "")
    try:
        sent_at = int(timestamp)
    except ValueError:
        raise ValueError("Invalid webhook timestamp") from None
    if not message_id or abs(time.time() - sent_at) > 300:
        raise ValueError("Missing or expired webhook metadata")
    signed_content = message_id.encode() + b"." + timestamp.encode() + b"." + raw
    expected = base64.b64encode(
        hmac.new(secret.encode(), signed_content, hashlib.sha256).digest()
    ).decode()
    valid = any(
        hmac.compare_digest(signature[3:], expected)
        for signature in signatures.split()
        if signature.startswith("v1,")
    )
    if not valid:
        raise ValueError("Invalid webhook signature")
    payload = json.loads(raw)
    if not isinstance(payload, dict):
        raise ValueError("Invalid webhook payload")
    return payload


@router.get("/plans")
def plans() -> dict[str, Any]:
    return {
        "plans": [
            {
                "id": "starter",
                "name": "Starter credits",
                "credits": 100000,
                "checkout_url": os.getenv("WHOP_STARTER_CHECKOUT_URL", ""),
            },
            {
                "id": "pro",
                "name": "Pro credits",
                "credits": 1000000,
                "checkout_url": os.getenv("WHOP_PRO_CHECKOUT_URL", ""),
            },
            {
                "id": "business",
                "name": "Business credits",
                "credits": 5000000,
                "checkout_url": os.getenv("WHOP_BUSINESS_CHECKOUT_URL", ""),
            },
        ]
    }


@router.get("/balance")
def balance(
    access: Annotated[TenantAccess, Depends(get_tenant_access)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    value = db.execute(
        text(
            "SELECT balance_credits FROM credit_balances WHERE tenant_id=:tenant AND user_id=:user"
        ),
        {"tenant": access.tenant_id, "user": access.user_id},
    ).scalar_one_or_none()
    return {"balance_credits": int(value or 0), "currency": "credits"}


@router.post("/whop/webhook")
async def whop_webhook(request: Request, db: Annotated[Session, Depends(get_db)]) -> dict[str, str]:
    secret = os.getenv("WHOP_WEBHOOK_SECRET", "")
    if not secret:
        raise HTTPException(status_code=503, detail="Whop webhook is not configured")
    try:
        event = _verify_whop_webhook(await request.body(), dict(request.headers), secret)
    except (ValueError, json.JSONDecodeError):
        raise HTTPException(
            status_code=400, detail="Invalid Whop webhook signature or payload"
        ) from None
    event_id = str(request.headers.get("webhook-id") or event.get("id") or "")
    event_type = str(event.get("type") or "")
    if not event_id:
        raise HTTPException(status_code=400, detail="Webhook event id is required")
    if event_type != "payment.succeeded":
        return {"status": "ignored"}
    data: Any = event.get("data")
    payment: dict[str, Any] = data if isinstance(data, dict) else {}
    metadata_value: Any = payment.get("metadata")
    metadata: dict[str, Any] = metadata_value if isinstance(metadata_value, dict) else {}
    tenant_id, user_id = metadata.get("tenant_id"), metadata.get("user_id")
    try:
        credits = int(metadata.get("credits", 0))
        tenant_uuid, user_uuid = uuid.UUID(str(tenant_id)), uuid.UUID(str(user_id))
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=422,
            detail="Payment metadata must include valid tenant_id, user_id and credits",
        ) from None
    if credits <= 0:
        raise HTTPException(
            status_code=422, detail="Payment metadata must include positive credits"
        )
    inserted = db.execute(
        text("""INSERT INTO whop_webhook_events(event_id,event_type)
            VALUES (:id,:type) ON CONFLICT (event_id) DO NOTHING RETURNING event_id"""),
        {"id": event_id, "type": event_type},
    ).scalar_one_or_none()
    if inserted is None:
        db.rollback()
        return {"status": "duplicate"}
    membership = db.execute(
        text("""SELECT 1 FROM tenant_memberships
            WHERE tenant_id=:tenant AND user_id=:user AND is_active=true"""),
        {"tenant": tenant_uuid, "user": user_uuid},
    ).first()
    if membership is None:
        db.rollback()
        raise HTTPException(
            status_code=422, detail="Payment metadata does not match an active tenant member"
        )
    db.execute(
        text("""INSERT INTO credit_balances(tenant_id,user_id,balance_credits)
            VALUES (:tenant,:user,:credits)
            ON CONFLICT (tenant_id,user_id) DO UPDATE SET
            balance_credits=credit_balances.balance_credits + EXCLUDED.balance_credits, updated_at=now()"""),
        {"tenant": tenant_uuid, "user": user_uuid, "credits": credits},
    )
    db.execute(
        text("""INSERT INTO credit_transactions(id,tenant_id,user_id,amount_credits,kind,reference)
            VALUES (:id,:tenant,:user,:credits,'purchase',:reference)"""),
        {
            "id": uuid.uuid4(),
            "tenant": tenant_uuid,
            "user": user_uuid,
            "credits": credits,
            "reference": event_id,
        },
    )
    db.commit()
    return {"status": "credited"}
