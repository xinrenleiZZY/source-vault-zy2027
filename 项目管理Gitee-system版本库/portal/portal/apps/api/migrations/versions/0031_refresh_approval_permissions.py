"""Invalidate cached principals after approval-center permission seeding."""
from __future__ import annotations

from alembic import op

revision = "0031"
down_revision = "0030"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        UPDATE iam_user_tenant
           SET perm_version = perm_version + 1,
               updated_at = now()
         WHERE deleted_at IS NULL
           AND status = 'active'
        """
    )


def downgrade() -> None:
    # Permission versions are monotonic; do not roll them back because doing
    # so could re-enable stale cached authorization snapshots.
    pass
