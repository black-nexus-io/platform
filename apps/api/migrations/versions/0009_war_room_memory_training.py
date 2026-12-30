"""Durable War Room, pgvector user memory and opt-in training data."""
from alembic import op

revision = "0009_war_room_memory_training"
down_revision = "0008_production_identity_credits"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("""
        CREATE TABLE nexus_agent_runs (
            id uuid PRIMARY KEY,
            tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            task text NOT NULL,
            model varchar(120) NOT NULL,
            status varchar(24) NOT NULL DEFAULT 'running',
            phases jsonb NOT NULL DEFAULT '[]'::jsonb,
            final_output text,
            revision_count integer NOT NULL DEFAULT 0,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now()
        )
    """)
    op.execute("CREATE INDEX ix_nexus_agent_runs_owner ON nexus_agent_runs(tenant_id,user_id,created_at DESC)")
    op.execute("""
        CREATE TABLE nexus_memory_items (
            id uuid PRIMARY KEY,
            tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            content text NOT NULL,
            category varchar(60) NOT NULL DEFAULT 'preference',
            embedding vector(384) NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now()
        )
    """)
    op.execute("CREATE INDEX ix_nexus_memory_owner ON nexus_memory_items(tenant_id,user_id,updated_at DESC)")
    op.execute("CREATE INDEX ix_nexus_memory_embedding ON nexus_memory_items USING hnsw (embedding vector_cosine_ops)")
    op.execute("""
        CREATE TABLE nexus_training_preferences (
            tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            enabled boolean NOT NULL DEFAULT false,
            updated_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (tenant_id,user_id)
        )
    """)
    op.execute("""
        CREATE TABLE nexus_training_examples (
            id uuid PRIMARY KEY,
            tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            kind varchar(8) NOT NULL CHECK (kind IN ('sft','dpo')),
            prompt text NOT NULL,
            chosen text NOT NULL,
            rejected text,
            source varchar(80) NOT NULL DEFAULT 'user_feedback',
            created_at timestamptz NOT NULL DEFAULT now(),
            CHECK ((kind='sft' AND rejected IS NULL) OR (kind='dpo' AND rejected IS NOT NULL))
        )
    """)
    op.execute("CREATE INDEX ix_nexus_training_owner ON nexus_training_examples(tenant_id,user_id,created_at DESC)")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS nexus_training_examples")
    op.execute("DROP TABLE IF EXISTS nexus_training_preferences")
    op.execute("DROP TABLE IF EXISTS nexus_memory_items")
    op.execute("DROP TABLE IF EXISTS nexus_agent_runs")
