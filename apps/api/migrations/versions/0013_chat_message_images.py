"""Persist image attachments on chat messages."""

from alembic import op

revision = "0013_chat_message_images"
down_revision = "0012_knowledge_base"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE chat_messages ADD COLUMN images jsonb NOT NULL DEFAULT '[]'::jsonb")


def downgrade() -> None:
    op.execute("ALTER TABLE chat_messages DROP COLUMN images")
