"""Switch pgvector memory to local Nomic 768-dimensional embeddings."""
from alembic import op

revision = "0010_nomic_memory_embeddings"
down_revision = "0009_war_room_memory_training"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_nexus_memory_embedding")
    op.execute("ALTER TABLE nexus_memory_items DROP COLUMN embedding")
    op.execute("ALTER TABLE nexus_memory_items ADD COLUMN embedding vector(768)")
    op.execute("CREATE INDEX ix_nexus_memory_embedding ON nexus_memory_items USING hnsw (embedding vector_cosine_ops)")
    op.execute("""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM nexus_memory_items WHERE embedding IS NULL) THEN
                ALTER TABLE nexus_memory_items ALTER COLUMN embedding SET NOT NULL;
            END IF;
        END $$;
    """)


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_nexus_memory_embedding")
    op.execute("ALTER TABLE nexus_memory_items DROP COLUMN embedding")
    op.execute("ALTER TABLE nexus_memory_items ADD COLUMN embedding vector(384)")
    op.execute("CREATE INDEX ix_nexus_memory_embedding ON nexus_memory_items USING hnsw (embedding vector_cosine_ops)")
