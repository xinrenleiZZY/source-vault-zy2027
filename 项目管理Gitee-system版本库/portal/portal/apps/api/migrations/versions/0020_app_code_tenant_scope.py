"""Scope application codes to a tenant."""
from __future__ import annotations

from alembic import op

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uk_apps_app_code")
    op.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS uk_apps_tenant_app_code
        ON apps (tenant_id, lower(app_code))
        WHERE app_code IS NOT NULL
        """
    )
    op.execute(
        """
        COMMENT ON COLUMN apps.app_code
        IS '第三方应用稳定编码；作为权限点命名空间，租户内唯一'
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uk_apps_tenant_app_code")
    op.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS uk_apps_app_code
        ON apps (lower(app_code))
        WHERE app_code IS NOT NULL
        """
    )
    op.execute(
        """
        COMMENT ON COLUMN apps.app_code
        IS '第三方应用稳定编码；作为权限点命名空间，全局唯一'
        """
    )
