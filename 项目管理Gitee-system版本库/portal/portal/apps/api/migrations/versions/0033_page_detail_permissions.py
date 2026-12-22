"""Split page and detail permissions for group, employee and exemptions."""
from __future__ import annotations

from alembic import op

revision = "0033"
down_revision = "0032"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        INSERT INTO iam_permission (
            tenant_id, code, perm_name, perm_type, module_code,
            resource_code, action_code, is_system, status
        )
        VALUES
            (0, 'portal:group-profile:read', '集团信息查看', 'menu',
             'portal', 'group-profile', 'read', true, 'enabled'),
            (0, 'portal:group-profile:details', '集团详细参数查看', 'button',
             'portal', 'group-profile', 'details', true, 'enabled'),
            (0, 'portal:api-docs:read', 'API文档查看', 'menu',
             'portal', 'api-docs', 'read', true, 'enabled'),
            (0, 'iam:employee:read', '员工列表查看', 'menu',
             'iam', 'employee', 'read', true, 'enabled'),
            (0, 'iam:permission-import-exemption:read',
             '权限导入免审授权查看', 'api',
             'iam', 'permission-import-exemption', 'read', true, 'enabled'),
            (0, 'iam:permission-import-exemption:assign',
             '权限导入免审授权配置', 'api',
             'iam', 'permission-import-exemption', 'assign', true, 'enabled')
        ON CONFLICT (code) WHERE deleted_at IS NULL DO UPDATE SET
            perm_name = EXCLUDED.perm_name,
            perm_type = EXCLUDED.perm_type,
            status = 'enabled',
            updated_at = now()
        """
    )
    op.execute(
        """
        INSERT INTO iam_role_permission (
            tenant_id, role_id, permission_id, effect, granted_at
        )
        SELECT r.tenant_id, r.id, p.id, 'allow', now()
          FROM iam_role r
          JOIN iam_permission p ON p.code IN (
              'portal:group-profile:read',
              'portal:group-profile:details'
          )
         WHERE r.deleted_at IS NULL
           AND r.status = 'enabled'
           AND EXISTS (
               SELECT 1 FROM iam_role_permission source_rp
               JOIN iam_permission source_p
                 ON source_p.id = source_rp.permission_id
                WHERE source_rp.tenant_id = r.tenant_id
                  AND source_rp.role_id = r.id
                  AND source_rp.effect = 'allow'
                  AND source_rp.deleted_at IS NULL
                  AND source_p.code = 'iam:tenant:read'
           )
           AND NOT EXISTS (
               SELECT 1 FROM iam_role_permission rp
                WHERE rp.tenant_id = r.tenant_id
                  AND rp.role_id = r.id
                  AND rp.permission_id = p.id
                  AND rp.deleted_at IS NULL
           )
        """
    )
    op.execute(
        """
        INSERT INTO iam_role_permission (
            tenant_id, role_id, permission_id, effect, granted_at
        )
        SELECT r.tenant_id, r.id, p.id, 'allow', now()
          FROM iam_role r
          JOIN iam_permission p ON p.code = 'iam:employee:read'
         WHERE r.deleted_at IS NULL
           AND r.status = 'enabled'
           AND EXISTS (
               SELECT 1 FROM iam_role_permission source_rp
               JOIN iam_permission source_p
                 ON source_p.id = source_rp.permission_id
                WHERE source_rp.tenant_id = r.tenant_id
                  AND source_rp.role_id = r.id
                  AND source_rp.effect = 'allow'
                  AND source_rp.deleted_at IS NULL
                  AND source_p.code = 'iam:user:read'
           )
           AND NOT EXISTS (
               SELECT 1 FROM iam_role_permission rp
                WHERE rp.tenant_id = r.tenant_id
                  AND rp.role_id = r.id
                  AND rp.permission_id = p.id
                  AND rp.deleted_at IS NULL
           )
        """
    )
    op.execute(
        """
        INSERT INTO iam_role_permission (
            tenant_id, role_id, permission_id, effect, granted_at
        )
        SELECT r.tenant_id, r.id, p.id, 'allow', now()
          FROM iam_role r
          JOIN iam_permission p ON p.code = 'portal:api-docs:read'
         WHERE r.deleted_at IS NULL
           AND r.status = 'enabled'
           AND NOT EXISTS (
               SELECT 1 FROM iam_role_permission rp
                WHERE rp.tenant_id = r.tenant_id
                  AND rp.role_id = r.id
                  AND rp.permission_id = p.id
                  AND rp.deleted_at IS NULL
           )
        """
    )
    op.execute(
        """
        INSERT INTO iam_role_permission (
            tenant_id, role_id, permission_id, effect, granted_at
        )
        SELECT r.tenant_id, r.id, p.id, 'allow', now()
          FROM iam_role r
          JOIN iam_permission p ON p.code IN (
              'iam:permission-import-exemption:read',
              'iam:permission-import-exemption:assign'
          )
         WHERE r.deleted_at IS NULL
           AND r.status = 'enabled'
           AND EXISTS (
               SELECT 1 FROM iam_role_permission source_rp
               JOIN iam_permission source_p
                 ON source_p.id = source_rp.permission_id
                WHERE source_rp.tenant_id = r.tenant_id
                  AND source_rp.role_id = r.id
                  AND source_rp.effect = 'allow'
                  AND source_rp.deleted_at IS NULL
                  AND source_p.code = 'iam:permission:assign'
           )
           AND NOT EXISTS (
               SELECT 1 FROM iam_role_permission rp
                WHERE rp.tenant_id = r.tenant_id
                  AND rp.role_id = r.id
                  AND rp.permission_id = p.id
                  AND rp.deleted_at IS NULL
           )
        """
    )
    op.execute(
        """
        UPDATE iam_user_tenant
           SET perm_version = perm_version + 1,
               updated_at = now()
         WHERE deleted_at IS NULL
           AND status = 'active'
        """
    )


def downgrade() -> None:
    codes = (
        "portal:group-profile:read",
        "portal:group-profile:details",
        "portal:api-docs:read",
        "iam:employee:read",
        "iam:permission-import-exemption:read",
        "iam:permission-import-exemption:assign",
    )
    quoted = ", ".join(f"'{code}'" for code in codes)
    op.execute(
        f"""
        DELETE FROM iam_role_permission rp
         USING iam_permission p
         WHERE rp.permission_id = p.id
           AND p.code IN ({quoted})
        """
    )
    op.execute(
        f"""
        DELETE FROM iam_permission
         WHERE code IN ({quoted})
        """
    )
