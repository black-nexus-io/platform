"""Production identity, model pricing, credit metering and Whop event ledger."""

import sqlalchemy as sa
from alembic import op

revision = "0008_production_identity_credits"
down_revision = "0007_usage_ledger"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("password_hash", sa.String(256), nullable=True))
    op.add_column(
        "nexus_usage_ledger",
        sa.Column("total_cost_usd", sa.Numeric(14, 8), nullable=False, server_default="0"),
    )
    op.add_column(
        "nexus_usage_ledger",
        sa.Column("credits_charged", sa.BigInteger(), nullable=False, server_default="0"),
    )
    op.create_table(
        "credit_balances",
        sa.Column(
            "tenant_id",
            sa.Uuid(),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("balance_credits", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("balance_credits >= 0", name="ck_credit_balance_nonnegative"),
    )
    op.create_table(
        "model_prices",
        sa.Column("model", sa.String(120), primary_key=True),
        sa.Column("input_usd_per_million", sa.Numeric(14, 8), nullable=False),
        sa.Column("output_usd_per_million", sa.Numeric(14, 8), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.CheckConstraint(
            "input_usd_per_million >= 0 AND output_usd_per_million >= 0",
            name="ck_model_price_nonnegative",
        ),
    )
    op.create_table(
        "credit_transactions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "tenant_id", sa.Uuid(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("amount_credits", sa.BigInteger(), nullable=False),
        sa.Column("kind", sa.String(30), nullable=False),
        sa.Column("reference", sa.String(200), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_table(
        "nexus_api_key_rate_limits",
        sa.Column(
            "api_key_id",
            sa.Uuid(),
            sa.ForeignKey("nexus_api_keys.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("window_started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("request_count", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_table(
        "whop_webhook_events",
        sa.Column("event_id", sa.String(200), primary_key=True),
        sa.Column("event_type", sa.String(120), nullable=False),
        sa.Column(
            "processed_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.execute(
        "INSERT INTO model_prices(model,input_usd_per_million,output_usd_per_million) VALUES ('Nexus 1 Pulse',0.20,0.20),('Nexus 1 Vector',0.20,0.20),('Nexus 1 Horizon',0.20,0.20) ON CONFLICT (model) DO NOTHING"
    )


def downgrade() -> None:
    op.drop_table("whop_webhook_events")
    op.drop_table("nexus_api_key_rate_limits")
    op.drop_table("credit_transactions")
    op.drop_table("model_prices")
    op.drop_table("credit_balances")
    op.drop_column("nexus_usage_ledger", "credits_charged")
    op.drop_column("nexus_usage_ledger", "total_cost_usd")
    op.drop_column("users", "password_hash")
