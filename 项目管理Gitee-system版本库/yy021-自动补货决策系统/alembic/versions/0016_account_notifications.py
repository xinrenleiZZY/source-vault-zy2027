"""账号级站内通知

Revision ID: 0016_account_notifications
Revises: 0015_portal_permissions
Create Date: 2026-11-02
"""

from alembic import op

revision = "0016_account_notifications"
down_revision = "0015_portal_permissions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS account_notifications (
            id BIGSERIAL PRIMARY KEY,
            username VARCHAR(100) NOT NULL,
            notification_key VARCHAR(200) NOT NULL,
            type VARCHAR(16) NOT NULL DEFAULT 'info',
            title VARCHAR(300) NOT NULL,
            description TEXT,
            href VARCHAR(1000),
            read_at TIMESTAMP,
            acknowledged_at TIMESTAMP,
            created_at TIMESTAMP NOT NULL DEFAULT now(),
            updated_at TIMESTAMP NOT NULL DEFAULT now(),
            CONSTRAINT uq_account_notifications_user_key
                UNIQUE (username, notification_key)
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_account_notifications_username "
        "ON account_notifications (username)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_account_notifications_created_at "
        "ON account_notifications (created_at)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_account_notifications_user_created "
        "ON account_notifications (username, created_at)"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS account_notifications")
