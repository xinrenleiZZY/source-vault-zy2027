"""Allow OSS image URLs in application icon values."""
from __future__ import annotations

from alembic import op

revision = "0050"
down_revision = "0049"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE apps
            ALTER COLUMN icon TYPE varchar(500)
        """
    )


def downgrade() -> None:
    op.execute(
        """
        UPDATE apps
           SET icon = '📦'
         WHERE char_length(icon) > 20
        """
    )
    op.execute(
        """
        ALTER TABLE apps
            ALTER COLUMN icon TYPE varchar(20)
        """
    )
