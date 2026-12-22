"""Add V1 global read permissions and an executive role template."""
from __future__ import annotations

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        INSERT INTO iam_permission (
            tenant_id, code, perm_name, perm_type, module_code, resource_code,
            action_code, perm_level, ancestors, is_wildcard, is_system,
            sort_order, status, description
        )
        SELECT 0, 'portal:app:read:all', '查看全部门户应用', 'api',
               'portal', 'app', 'read:all', 1, '/', false, true,
               20, 'enabled', '高管只读：查看全部启用应用，不授予修改能力'
        WHERE NOT EXISTS (
            SELECT 1 FROM iam_permission
            WHERE code = 'portal:app:read:all' AND deleted_at IS NULL
        )
        """
    )
    op.execute(
        """
        INSERT INTO iam_permission (
            tenant_id, code, perm_name, perm_type, module_code, resource_code,
            action_code, perm_level, ancestors, is_wildcard, is_system,
            sort_order, status, description
        )
        SELECT 0, 'portal:vm:read:all', '查看全部虚拟桌面', 'api',
               'portal', 'vm', 'read:all', 1, '/', false, true,
               21, 'enabled', '高管只读：查看全部启用虚拟桌面，不授予修改或连接能力'
        WHERE NOT EXISTS (
            SELECT 1 FROM iam_permission
            WHERE code = 'portal:vm:read:all' AND deleted_at IS NULL
        )
        """
    )
    op.execute(
        """
        INSERT INTO iam_role (
            tenant_id, role_code, role_name, role_type, scope_level,
            is_system, is_assignable, sort_order, status, description
        )
        SELECT 1, 'executive', '高管', 'business', 'tenant',
               false, true, 3, 'enabled',
               'BOSS/高管只读角色模板；人员由管理页面分配'
        WHERE NOT EXISTS (
            SELECT 1 FROM iam_role
            WHERE tenant_id = 1 AND deleted_at IS NULL
              AND (role_code = 'executive' OR role_name = '高管')
        )
        """
    )
    op.execute(
        """
        INSERT INTO roles (name, description, is_system)
        SELECT 'executive', 'BOSS/高管只读角色模板', false
        WHERE NOT EXISTS (SELECT 1 FROM roles WHERE name = 'executive')
        """
    )
    op.execute(
        """
        UPDATE iam_role
        SET legacy_role_id = (SELECT id FROM roles WHERE name = 'executive')
        WHERE tenant_id = 1 AND role_code = 'executive'
          AND deleted_at IS NULL AND legacy_role_id IS NULL
        """
    )
    op.execute(
        """
        INSERT INTO iam_role_permission (
            tenant_id, role_id, permission_id, effect, granted_at, remark
        )
        SELECT 1, r.id, p.id, 'allow', now(), 'V1 executive template'
        FROM iam_role r
        JOIN iam_permission p ON p.deleted_at IS NULL AND p.status = 'enabled'
        WHERE r.tenant_id = 1 AND r.role_code = 'executive' AND r.deleted_at IS NULL
          AND p.code IN (
              'iam:profile:read', 'iam:profile:update',
              'portal:analytics:read', 'portal:app:read',
              'portal:app:read:all', 'portal:notification:read',
              'portal:notification:write', 'portal:search:read',
              'portal:vm:read', 'portal:vm:read:all'
          )
        ON CONFLICT (tenant_id, role_id, permission_id)
          WHERE deleted_at IS NULL DO NOTHING
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DELETE FROM iam_role_permission
        WHERE role_id IN (
            SELECT id FROM iam_role
            WHERE tenant_id = 1 AND role_code = 'executive'
        )
        """
    )
    op.execute(
        """
        DELETE FROM iam_role
        WHERE tenant_id = 1 AND role_code = 'executive'
          AND NOT EXISTS (
              SELECT 1 FROM iam_user_role ur
              WHERE ur.role_id = iam_role.id AND ur.deleted_at IS NULL
          )
        """
    )
    op.execute(
        """
        DELETE FROM roles
        WHERE name = 'executive'
          AND NOT EXISTS (
              SELECT 1 FROM iam_role r
              WHERE r.legacy_role_id = roles.id AND r.deleted_at IS NULL
          )
          AND NOT EXISTS (SELECT 1 FROM user_roles ur WHERE ur.role_id = roles.id)
          AND NOT EXISTS (SELECT 1 FROM app_roles ar WHERE ar.role_id = roles.id)
          AND NOT EXISTS (SELECT 1 FROM vm_roles vr WHERE vr.role_id = roles.id)
        """
    )
    op.execute(
        """
        DELETE FROM iam_permission
        WHERE code IN ('portal:app:read:all', 'portal:vm:read:all')
          AND NOT EXISTS (
              SELECT 1 FROM iam_role_permission rp
              WHERE rp.permission_id = iam_permission.id AND rp.deleted_at IS NULL
          )
        """
    )
