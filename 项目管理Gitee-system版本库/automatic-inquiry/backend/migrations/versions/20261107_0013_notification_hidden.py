"""Persist cleared notification visibility.

Revision ID: 20261107_0013
Revises: 20261107_0012
"""

from alembic import op


revision = "20261107_0013"
down_revision = "20261107_0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE ops.notifications "
        "ADD COLUMN IF NOT EXISTS hidden_at BIGINT"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_notifications_user_visible "
        "ON ops.notifications(username, created_at DESC) "
        "WHERE hidden_at IS NULL"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ops.idx_notifications_user_visible")
    op.execute(
        "ALTER TABLE ops.notifications DROP COLUMN IF EXISTS hidden_at"
    )
