"""站内通知清除已读

Revision ID: 0021_notification_clear_read
Revises: 0020_analysis_plans
Create Date: 2026-11-04
"""

from alembic import op

revision = "0021_notification_clear_read"
down_revision = "0020_analysis_plans"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE account_notifications "
        "ADD COLUMN IF NOT EXISTS dismissed_at TIMESTAMP"
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE account_notifications "
        "DROP COLUMN IF EXISTS dismissed_at"
    )
