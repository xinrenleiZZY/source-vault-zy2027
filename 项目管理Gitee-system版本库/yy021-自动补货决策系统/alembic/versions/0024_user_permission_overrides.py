"""用户级权限允许/拒绝覆盖

Revision ID: 0024_user_permission_overrides
Revises: 0023_portal_identity_v3
Create Date: 2026-11-26
"""

from alembic import op


revision = "0024_user_permission_overrides"
down_revision = "0023_portal_identity_v3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE portal_accounts "
        "ADD COLUMN IF NOT EXISTS permission_allow_json TEXT NOT NULL DEFAULT '[]'"
    )
    op.execute(
        "ALTER TABLE portal_accounts "
        "ADD COLUMN IF NOT EXISTS permission_deny_json TEXT NOT NULL DEFAULT '[]'"
    )
    # 原有的本地身份分配取消，等下一次门户登录按新映射重新同步。
    op.execute(
        "UPDATE portal_accounts SET system_level = 'viewer' "
        "WHERE system_level = 'supervisor'"
    )
    op.execute(
        "UPDATE portal_accounts SET system_level = 'operator' "
        "WHERE system_level = 'assistant'"
    )
    op.execute(
        "UPDATE portal_accounts SET system_level = 'guest' "
        "WHERE system_level = 'custom'"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE portal_accounts DROP COLUMN IF EXISTS permission_deny_json")
    op.execute("ALTER TABLE portal_accounts DROP COLUMN IF EXISTS permission_allow_json")
