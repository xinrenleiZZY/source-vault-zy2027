"""Rename the primary tenant shown as resource owner."""
from __future__ import annotations

from alembic import op

revision = "0044"
down_revision = "0043"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        UPDATE iam_tenant
           SET name = '桓荣集团・枢纽',
               updated_at = now()
         WHERE id = 1
           AND code = 'hzxjt'
           AND deleted_at IS NULL
        """
    )


def downgrade() -> None:
    op.execute(
        """
        UPDATE iam_tenant
           SET name = '集团入口[选这个]',
               updated_at = now()
         WHERE id = 1
           AND code = 'hzxjt'
           AND deleted_at IS NULL
        """
    )
