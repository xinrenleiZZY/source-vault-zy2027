"""Add optional health-check settings to registered applications."""
from __future__ import annotations

from alembic import op

revision = "0038"
down_revision = "0037"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE apps
            ADD COLUMN IF NOT EXISTS health_check_url varchar(500) NULL,
            ADD COLUMN IF NOT EXISTS health_check_enabled boolean
                NOT NULL DEFAULT true
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE apps
            DROP COLUMN IF EXISTS health_check_enabled,
            DROP COLUMN IF EXISTS health_check_url
        """
    )
