"""Separate tenant unbinding from account-wide permanent deletion."""
from __future__ import annotations

from alembic import op

revision = "0028"
down_revision = "0027"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        UPDATE iam_permission
           SET perm_name = '解绑当前租户用户',
               updated_at = now()
         WHERE code = 'iam:user:delete'
           AND deleted_at IS NULL
        """
    )
    op.execute(
        """
        INSERT INTO iam_permission (
            tenant_id, code, perm_name, perm_type, module_code,
            resource_code, action_code, is_system, status
        )
        VALUES (
            0, 'iam:user:purge', '永久删除用户（全部租户）', 'api', 'iam',
            'user', 'purge', true, 'enabled'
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
           AND p.code = 'iam:user:purge'
        """
    )
    op.execute(
        """
        DELETE FROM iam_permission
         WHERE code = 'iam:user:purge'
        """
    )
    op.execute(
        """
        UPDATE iam_permission
           SET perm_name = '用户删除',
               updated_at = now()
         WHERE code = 'iam:user:delete'
           AND deleted_at IS NULL
        """
    )
