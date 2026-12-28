"""Add and assign employee profile confirmation permission."""
from __future__ import annotations

from alembic import op

revision = "0052"
down_revision = "0051"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        INSERT INTO iam_permission (
            tenant_id, code, perm_name, perm_type, module_code,
            resource_code, action_code, http_method, path_pattern,
            is_system, status, description
        )
        SELECT 0, 'portal:employee-profile:confirm', '确认员工档案资料',
               'api', 'portal', 'employee-profile', 'confirm',
               'POST', '/api/employee-binding/me/*', true, 'enabled',
               '确认、刷新和维持本人员工档案资料与人事系统的关联'
        WHERE NOT EXISTS (
            SELECT 1
              FROM iam_permission
             WHERE tenant_id = 0
               AND code = 'portal:employee-profile:confirm'
               AND deleted_at IS NULL
        )
        """
    )
    op.execute(
        """
        INSERT INTO iam_role_permission (
            tenant_id, role_id, permission_id, effect, granted_at, remark
        )
        SELECT r.tenant_id, r.id, p.id, 'allow', now(),
               'Assign employee profile confirmation to employee roles'
          FROM iam_role r
          JOIN iam_tenant t
            ON t.id = r.tenant_id
           AND t.deleted_at IS NULL
          CROSS JOIN iam_permission p
         WHERE r.role_code = 'employee'
           AND r.deleted_at IS NULL
           AND p.tenant_id = 0
           AND p.code = 'portal:employee-profile:confirm'
           AND p.deleted_at IS NULL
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
                 JOIN iam_permission p ON p.id = rp.permission_id
                WHERE p.code = 'portal:employee-profile:confirm'
           )
        """
    )
    op.execute(
        """
        DELETE FROM iam_role_permission rp
         USING iam_permission p
         WHERE rp.permission_id = p.id
           AND p.code = 'portal:employee-profile:confirm'
        """
    )
    op.execute(
        """
        DELETE FROM iam_permission
         WHERE tenant_id = 0
           AND code = 'portal:employee-profile:confirm'
        """
    )
