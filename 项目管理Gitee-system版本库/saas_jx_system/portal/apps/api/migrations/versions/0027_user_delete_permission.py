"""Add an independent permission for deleting users."""
from __future__ import annotations

from alembic import op

revision = "0027"
down_revision = "0026"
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
            0, 'iam:user:delete', '用户删除', 'api', 'iam',
            'user', 'delete', true, 'enabled'
        )
        ON CONFLICT (code) WHERE deleted_at IS NULL DO UPDATE SET
            perm_name = EXCLUDED.perm_name,
            status = 'enabled',
            updated_at = now()
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DELETE FROM iam_role_permission rp
         USING iam_permission p
         WHERE rp.permission_id = p.id
           AND p.code = 'iam:user:delete'
        """
    )
    op.execute(
        """
        DELETE FROM iam_permission
         WHERE code = 'iam:user:delete'
        """
    )
