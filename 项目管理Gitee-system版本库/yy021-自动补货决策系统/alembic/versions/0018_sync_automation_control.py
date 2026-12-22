"""global sync automation control and daily window

Revision ID: 0018_sync_automation_control
Revises: 0017_incremental_sync_runtime
Create Date: 2026-11-03
"""

from alembic import op

revision = "0018_sync_automation_control"
down_revision = "0017_incremental_sync_runtime"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS sync_automation_state (
            id INTEGER PRIMARY KEY,
            enabled BOOLEAN NOT NULL DEFAULT FALSE,
            timed_window_enabled BOOLEAN NOT NULL DEFAULT TRUE,
            window_start VARCHAR(5) NOT NULL DEFAULT '08:00',
            window_end VARCHAR(5) NOT NULL DEFAULT '21:00',
            updated_at TIMESTAMP NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        """
        INSERT INTO sync_automation_state
            (id, enabled, timed_window_enabled, window_start, window_end)
        VALUES (1, FALSE, TRUE, '08:00', '21:00')
        ON CONFLICT (id) DO NOTHING
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS sync_automation_state")
