"""Add notification source synchronization cursor.

Revision ID: 20261107_0009
Revises: 20261107_0008
Create Date: 2026-11-07
"""

from alembic import op


revision = "20261107_0009"
down_revision = "20261107_0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS ops.notification_sync_state (
            username    TEXT NOT NULL,
            source      TEXT NOT NULL,
            cursor      BIGINT NOT NULL DEFAULT 0,
            updated_at  BIGINT NOT NULL,
            PRIMARY KEY (username, source)
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS ops.notification_sync_state")
