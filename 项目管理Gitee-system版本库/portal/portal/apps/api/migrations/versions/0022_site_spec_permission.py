"""Add the site resource specification visibility permission."""
from __future__ import annotations

from alembic import op

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        INSERT INTO iam_permission (
            tenant_id, code, perm_name, perm_type, module_code,
            resource_code, action_code, is_system, status
        )
        VALUES (
            0, 'portal:site:spec_read', '站点资源规格查看', 'api',
            'portal', 'site', 'spec_read', true, 'enabled'
        )
        ON CONFLICT (code) WHERE deleted_at IS NULL DO UPDATE SET
            perm_name = EXCLUDED.perm_name,
            perm_type = EXCLUDED.perm_type,
            module_code = EXCLUDED.module_code,
            resource_code = EXCLUDED.resource_code,
            action_code = EXCLUDED.action_code,
            is_system = EXCLUDED.is_system,
            status = 'enabled',
            updated_at = now()
        """
    )
    op.execute(
        """
        UPDATE iam_user_tenant
           SET perm_version = perm_version + 1,
               updated_at = now()
         WHERE deleted_at IS NULL
        """
    )


def downgrade() -> None:
    op.execute(
        "DELETE FROM iam_permission WHERE code = 'portal:site:spec_read'"
    )
    op.execute(
        """
        UPDATE iam_user_tenant
           SET perm_version = perm_version + 1,
               updated_at = now()
         WHERE deleted_at IS NULL
        """
    )
