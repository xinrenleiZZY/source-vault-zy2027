"""Add account-level Xiao Hui conversation history."""
from __future__ import annotations

from alembic import op

revision = "0042"
down_revision = "0041"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS ai_conversation (
            id               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            tenant_id        bigint NOT NULL,
            user_id          integer NOT NULL,
            title            varchar(120) NOT NULL DEFAULT '新对话',
            messages         jsonb NOT NULL DEFAULT '[]'::jsonb,
            pinned_at        timestamptz NULL,
            archived_at      timestamptz NULL,
            last_message_at  timestamptz NULL,
            message_count    integer NOT NULL DEFAULT 0,
            created_at       timestamptz NOT NULL DEFAULT now(),
            updated_at       timestamptz NOT NULL DEFAULT now(),
            deleted_at       timestamptz NULL
        )
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_ai_conversation_owner
            ON ai_conversation (
                tenant_id,
                user_id,
                deleted_at,
                archived_at,
                pinned_at DESC,
                last_message_at DESC
            )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS ai_conversation")
