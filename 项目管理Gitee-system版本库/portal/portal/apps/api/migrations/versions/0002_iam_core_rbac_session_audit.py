"""Create IAM core, RBAC, session and audit tables."""
from __future__ import annotations

from alembic import op

from migrations.sql_utils import run_sql_file

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for name in (
        "一期_01_iam_core.sql",
        "一期_02_iam_rbac.sql",
        "一期_05_iam_session.sql",
        "一期_06_sys_audit.sql",
    ):
        run_sql_file(name)


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE IF EXISTS sys_audit_log CASCADE;
        DROP TABLE IF EXISTS iam_refresh_token CASCADE;
        DROP TABLE IF EXISTS iam_user_session CASCADE;
        DROP TABLE IF EXISTS iam_user_role CASCADE;
        DROP TABLE IF EXISTS iam_role_permission CASCADE;
        DROP TABLE IF EXISTS iam_permission CASCADE;
        DROP TABLE IF EXISTS iam_role CASCADE;
        DROP TABLE IF EXISTS iam_login_log CASCADE;
        DROP TABLE IF EXISTS iam_user_tenant CASCADE;
        DROP TABLE IF EXISTS iam_user CASCADE;
        DROP TABLE IF EXISTS iam_tenant CASCADE;
        DROP FUNCTION IF EXISTS fn_iam_role_permission_bump_pv();
        DROP FUNCTION IF EXISTS fn_iam_user_role_bump_pv();
        DROP FUNCTION IF EXISTS fn_iam_assert_membership();
        DROP FUNCTION IF EXISTS fn_iam_assert_role_tenant();
        DROP FUNCTION IF EXISTS fn_sys_audit_log_create_partition(date);
        DROP SEQUENCE IF EXISTS sys_audit_log_id_seq;
        """
    )

