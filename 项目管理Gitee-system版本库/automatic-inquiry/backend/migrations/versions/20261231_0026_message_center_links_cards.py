"""Add normalized link URLs and rebuild card/link message content."""

from alembic import op


revision = "20261231_0026"
down_revision = "20261231_0025"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE ops.message_center_messages "
        "ADD COLUMN IF NOT EXISTS link_url TEXT NOT NULL DEFAULT ''"
    )
    op.execute(
        "UPDATE ops.message_center_conversations "
        "SET history_message_id='', last_message_role=''"
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE ops.message_center_messages "
        "DROP COLUMN IF EXISTS link_url"
    )

