"""Seed IAM tenant, permissions and roles."""
from __future__ import annotations

from alembic import op

from migrations.sql_utils import run_sql_file

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    run_sql_file("一期_03_iam_seed.sql")


def downgrade() -> None:
    # Seed data is intentionally retained on downgrade; remove it only with a
    # reviewed data-repair operation after a backup.
    pass

