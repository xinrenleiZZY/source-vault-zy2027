"""Grant employee list read permission required for first-time confirmation."""
from __future__ import annotations

from alembic import op

revision = "0053"
down_revision = "0052"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        INSERT INTO iam_role_permission (
            tenant_id, role_id, permission_id, effect, granted_at, remark
        )
        SELECT r.tenant_id, r.id, p.id, 'allow', now(),
               'Employee profile confirmation requires employee list lookup'
          FROM iam_role r
          JOIN iam_tenant t
            ON t.id = r.tenant_id
           AND t.deleted_at IS NULL
          JOIN iam_permission p
            ON p.code = 'attendance:employee:read'
           AND p.deleted_at IS NULL
         WHERE r.role_code = 'employee'
           AND r.deleted_at IS NULL
           AND NOT EXISTS (
               SELECT 1
                 FROM iam_role_permission rp
                WHERE rp.tenant_id = r.tenant_id
                  AND rp.role_id = r.id
                  AND rp.permission_id = p.id
                  AND rp.deleted_at IS NULL
           )
        """
    )
    op.execute(
        """
        UPDATE iam_user_tenant ut
           SET perm_version = ut.perm_version + 1,
               updated_at = now()
         WHERE ut.deleted_at IS NULL
           AND ut.tenant_id IN (
               SELECT DISTINCT r.tenant_id
                 FROM iam_role r
                WHERE r.role_code = 'employee'
                  AND r.deleted_at IS NULL
           )
        """
    )


def downgrade() -> None:
    op.execute(
        """
        UPDATE iam_user_tenant ut
           SET perm_version = ut.perm_version + 1,
               updated_at = now()
         WHERE ut.deleted_at IS NULL
           AND ut.tenant_id IN (
               SELECT DISTINCT rp.tenant_id
                 FROM iam_role_permission rp
                WHERE rp.remark =
                    'Employee profile confirmation requires employee list lookup'
           )
        """
    )
    op.execute(
        """
        DELETE FROM iam_role_permission
         WHERE remark =
               'Employee profile confirmation requires employee list lookup'
        """
    )
