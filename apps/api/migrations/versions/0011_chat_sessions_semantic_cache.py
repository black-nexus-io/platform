"""Add tenant-scoped chat history and semantic response cache."""
from alembic import op

revision = "0011_sessions_cache"
down_revision = "0010_nomic_memory_embeddings"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE chat_sessions (
            id uuid PRIMARY KEY,
            tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            title varchar(240) NOT NULL DEFAULT 'New conversation',
            model varchar(120) NOT NULL,
            mode varchar(32) NOT NULL DEFAULT 'chat',
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE (id, tenant_id, user_id)
        )
    """)
    op.execute("CREATE INDEX ix_chat_sessions_owner ON chat_sessions(tenant_id,user_id,updated_at DESC)")
    op.execute("""
        CREATE TABLE chat_messages (
            id uuid PRIMARY KEY,
            session_id uuid NOT NULL,
            tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            role varchar(16) NOT NULL CHECK (role IN ('system','user','assistant')),
            content text NOT NULL,
            model varchar(120),
            created_at timestamptz NOT NULL DEFAULT now(),
            FOREIGN KEY (session_id,tenant_id,user_id)
                REFERENCES chat_sessions(id,tenant_id,user_id) ON DELETE CASCADE
        )
    """)
    op.execute("CREATE INDEX ix_chat_messages_session ON chat_messages(session_id,created_at)")
    op.execute("""
        CREATE TABLE nexus_semantic_cache (
            id uuid PRIMARY KEY,
            tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            model varchar(120) NOT NULL,
            request_fingerprint varchar(64) NOT NULL,
            embedding_model varchar(120) NOT NULL,
            prompt_hash varchar(64) NOT NULL,
            prompt_text text NOT NULL,
            response_text text NOT NULL,
            embedding vector(768) NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            expires_at timestamptz NOT NULL,
            UNIQUE (tenant_id,model,prompt_hash)
        )
    """)
    op.execute("CREATE INDEX ix_nexus_semantic_cache_owner ON nexus_semantic_cache(tenant_id,model,expires_at)")
    op.execute("CREATE INDEX ix_nexus_semantic_cache_embedding ON nexus_semantic_cache USING hnsw (embedding vector_cosine_ops)")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS nexus_semantic_cache")
    op.execute("DROP TABLE IF EXISTS chat_messages")
    op.execute("DROP TABLE IF EXISTS chat_sessions")
