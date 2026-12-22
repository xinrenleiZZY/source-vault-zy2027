"""Align the PostgreSQL notification table name with the application API."""

from alembic import op

revision = "20261028_0002"
down_revision = "20261028_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE IF EXISTS ops.notification RENAME TO notifications")
    op.execute(
        "ALTER INDEX IF EXISTS ops.idx_notification_user_time "
        "RENAME TO idx_notifications_user_time"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE IF EXISTS ops.notifications RENAME TO notification")
    op.execute(
        "ALTER INDEX IF EXISTS ops.idx_notifications_user_time "
        "RENAME TO idx_notification_user_time"
    )
