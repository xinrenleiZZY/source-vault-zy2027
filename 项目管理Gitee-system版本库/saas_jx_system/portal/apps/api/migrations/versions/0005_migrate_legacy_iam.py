"""Migrate legacy users/roles and repair compatibility mappings."""
from __future__ import annotations

from alembic import op
from sqlalchemy import text

from migrations.sql_utils import run_sql_file

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    old_users = bind.execute(text("SELECT count(*) FROM users")).scalar_one()
    if old_users:
        run_sql_file("一期_04_migrate_v0.sql")
        # Repair rows that may have been inserted by an earlier partial run.
        bind.execute(
            text(
                """
                UPDATE iam_user iu
                   SET legacy_user_id = u.id,
                       email = COALESCE(NULLIF(btrim(u.email), ''), iu.email)
                  FROM users u
                 WHERE iu.username = btrim(u.username)
                   AND iu.legacy_user_id IS NULL
                   AND iu.deleted_at IS NULL
                """
            )
        )
        bind.execute(
            text(
                """
                UPDATE iam_role ir
                   SET legacy_role_id = r.id
                  FROM roles r
                 WHERE ir.tenant_id = 1
                   AND ir.legacy_role_id IS NULL
                   AND ir.role_code = lower(btrim(r.name))
                   AND ir.deleted_at IS NULL
                """
            )
        )


def downgrade() -> None:
    pass

