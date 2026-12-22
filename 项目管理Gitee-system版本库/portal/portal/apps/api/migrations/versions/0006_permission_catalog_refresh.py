"""Idempotently refresh the phase-1 permission catalogue and role mappings."""
from __future__ import annotations

from alembic import op

from migrations.sql_utils import run_sql_file

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # The seed script is deliberately ON CONFLICT based, so this is safe for
    # databases that were migrated before the full route matrix was registered.
    run_sql_file("一期_03_iam_seed.sql")


def downgrade() -> None:
    pass

