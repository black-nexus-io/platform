"""Atomic model-cost calculation and tenant credit charging."""

from decimal import ROUND_CEILING, Decimal

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.auth import TenantAccess

CREDITS_PER_USD = Decimal("1000000")


def ensure_positive_balance(db: Session, access: TenantAccess) -> None:
    balance = db.execute(
        text("""SELECT balance_credits FROM credit_balances
        WHERE tenant_id=:tenant AND user_id=:user"""),
        {"tenant": access.tenant_id, "user": access.user_id},
    ).scalar_one_or_none()
    if balance is None or int(balance) <= 0:
        raise HTTPException(
            status_code=402, detail="Insufficient credits. Add credits to continue."
        )


def record_metered_usage(
    db: Session,
    access: TenantAccess,
    endpoint: str,
    model: str,
    input_tokens: int,
    output_tokens: int,
    duration_ms: int,
) -> None:
    price = (
        db.execute(
            text("""SELECT input_usd_per_million, output_usd_per_million
        FROM model_prices WHERE model=:model AND active=true"""),
            {"model": model},
        )
        .mappings()
        .first()
    )
    if price is None:
        db.rollback()
        raise HTTPException(
            status_code=503, detail=f"No active price is configured for model '{model}'"
        )
    cost = (
        Decimal(input_tokens) * Decimal(price["input_usd_per_million"])
        + Decimal(output_tokens) * Decimal(price["output_usd_per_million"])
    ) / Decimal(1_000_000)
    credits = int((cost * CREDITS_PER_USD).to_integral_value(rounding=ROUND_CEILING))
    if credits:
        updated = db.execute(
            text("""UPDATE credit_balances SET balance_credits=balance_credits-:credits, updated_at=now()
            WHERE tenant_id=:tenant AND user_id=:user AND balance_credits >= :credits RETURNING balance_credits"""),
            {"credits": credits, "tenant": access.tenant_id, "user": access.user_id},
        ).scalar_one_or_none()
        if updated is None:
            db.rollback()
            raise HTTPException(
                status_code=402,
                detail="Insufficient credits for this request. Add credits to continue.",
            )
        db.execute(
            text("""INSERT INTO credit_transactions(id,tenant_id,user_id,amount_credits,kind,reference)
            VALUES (:id,:tenant,:user,:amount,'usage',:reference)"""),
            {
                "id": __import__("uuid").uuid4(),
                "tenant": access.tenant_id,
                "user": access.user_id,
                "amount": -credits,
                "reference": endpoint,
            },
        )
    db.execute(
        text("""INSERT INTO nexus_usage_ledger
        (id,tenant_id,user_id,api_key_id,endpoint,model,input_tokens,output_tokens,duration_ms,total_cost_usd,credits_charged)
        VALUES (:id,:tenant,:user,:key,:endpoint,:model,:input,:output,:duration,:cost,:credits)"""),
        {
            "id": __import__("uuid").uuid4(),
            "tenant": access.tenant_id,
            "user": access.user_id,
            "key": access.api_key_id,
            "endpoint": endpoint,
            "model": model,
            "input": input_tokens,
            "output": output_tokens,
            "duration": duration_ms,
            "cost": cost,
            "credits": credits,
        },
    )
    db.commit()


def charge_zero_trace_usage(
    db: Session,
    access: TenantAccess,
    model: str,
    input_tokens: int,
    output_tokens: int,
) -> None:
    """Charge credits without writing request-level usage, identity, or content records."""
    price = db.execute(
        text("""SELECT input_usd_per_million, output_usd_per_million
            FROM model_prices WHERE model=:model AND active=true"""),
        {"model": model},
    ).mappings().first()
    if price is None:
        db.rollback()
        raise HTTPException(status_code=503, detail="No active price is configured for this model")
    cost = (
        Decimal(input_tokens) * Decimal(price["input_usd_per_million"])
        + Decimal(output_tokens) * Decimal(price["output_usd_per_million"])
    ) / Decimal(1_000_000)
    credits = int((cost * CREDITS_PER_USD).to_integral_value(rounding=ROUND_CEILING))
    if credits:
        updated = db.execute(
            text("""UPDATE credit_balances SET balance_credits=balance_credits-:credits, updated_at=now()
                WHERE tenant_id=:tenant AND user_id=:user AND balance_credits >= :credits
                RETURNING balance_credits"""),
            {"credits": credits, "tenant": access.tenant_id, "user": access.user_id},
        ).scalar_one_or_none()
        if updated is None:
            db.rollback()
            raise HTTPException(status_code=402, detail="Insufficient credits for this request")
    db.commit()
