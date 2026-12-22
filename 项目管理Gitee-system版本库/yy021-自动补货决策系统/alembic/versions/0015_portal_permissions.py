"""门户账号与内部权限方案

Revision ID: 0015_portal_permissions
Revises: 0014_logistics_arrival
Create Date: 2026-11-02
"""

from alembic import op


revision = "0015_portal_permissions"
down_revision = "0014_logistics_arrival"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS portal_accounts (
            id BIGSERIAL PRIMARY KEY,
            portal_user_id BIGINT NOT NULL UNIQUE,
            username VARCHAR(100) NOT NULL UNIQUE,
            display_name VARCHAR(100),
            avatar_url TEXT,
            portal_roles_json TEXT NOT NULL DEFAULT '[]',
            system_level VARCHAR(20) NOT NULL DEFAULT 'operator',
            custom_permissions_json TEXT,
            portal_is_admin BOOLEAN NOT NULL DEFAULT FALSE,
            first_seen_at TIMESTAMP NOT NULL DEFAULT now(),
            last_login_at TIMESTAMP NOT NULL DEFAULT now(),
            last_seen_at TIMESTAMP NOT NULL DEFAULT now(),
            updated_at TIMESTAMP NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_portal_accounts_portal_user_id "
        "ON portal_accounts (portal_user_id)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_portal_accounts_username "
        "ON portal_accounts (username)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_portal_accounts_system_level "
        "ON portal_accounts (system_level)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_portal_accounts_last_login_at "
        "ON portal_accounts (last_login_at)"
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS permission_role_templates (
            level VARCHAR(20) PRIMARY KEY,
            permissions_json TEXT NOT NULL DEFAULT '[]',
            updated_by VARCHAR(100),
            updated_at TIMESTAMP NOT NULL DEFAULT now()
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS permission_role_templates")
    op.execute("DROP TABLE IF EXISTS portal_accounts")
