"""Store detailed Xiao Hui tool and subsystem usage."""
from __future__ import annotations

from alembic import op

revision = "0041"
down_revision = "0040"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE xiaohui_usage_event
            ADD COLUMN IF NOT EXISTS tool_details jsonb
                NOT NULL DEFAULT '[]'::jsonb
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE xiaohui_usage_event
            DROP COLUMN IF EXISTS tool_details
        """
    )
