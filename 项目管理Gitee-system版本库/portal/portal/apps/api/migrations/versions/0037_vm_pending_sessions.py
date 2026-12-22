"""Separate pending VM connection tickets from activated connections."""
from __future__ import annotations

from alembic import op

revision = "0037"
down_revision = "0036"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE vm_connection_sessions
        ADD COLUMN IF NOT EXISTS activated_at timestamp with time zone NULL
        """
    )
    # Historical sessions were created directly by the old connector flow.
    op.execute(
        """
        UPDATE vm_connection_sessions
           SET activated_at = connected_at
         WHERE activated_at IS NULL
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_vm_session_vm_activated_heartbeat
            ON vm_connection_sessions (vm_id, activated_at, last_heartbeat_at)
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_vm_session_vm_activated_heartbeat")
    op.execute(
        "ALTER TABLE vm_connection_sessions DROP COLUMN IF EXISTS activated_at"
    )
