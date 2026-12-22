"""Grant the Skill alert monitor a dedicated least-privilege read role."""
from __future__ import annotations

from alembic import op

revision = "0035"
down_revision = "0034"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        INSERT INTO iam_role (
            tenant_id, role_code, role_name, role_type, scope_level,
            is_system, is_assignable, sort_order, status, description
        )
        VALUES (
            1, 'skill_alert_service', 'Skill 通知服务', 'app', 'tenant',
            false, false, 950, 'enabled',
            '仅供门户后台读取 Skill 最新运行状态并生成异常通知'
        )
        ON CONFLICT (tenant_id, role_code) WHERE deleted_at IS NULL DO UPDATE SET
            role_name = EXCLUDED.role_name,
            status = 'enabled',
            updated_at = now()
        """
    )
    op.execute(
        """
        INSERT INTO iam_role_permission (
            tenant_id, role_id, permission_id, effect, granted_at, remark
        )
        SELECT 1, r.id, p.id, 'allow', now(), 'Skill alert monitor read-only'
          FROM iam_role r
          JOIN iam_permission p
            ON p.code IN (
                'hzx_skill:overview:read',
                'hzx_skill:department:read',
                'hzx_skill:skill:read',
                'hzx_skill:run_history:read'
            )
           AND p.deleted_at IS NULL
           AND p.status = 'enabled'
         WHERE r.tenant_id = 1
           AND r.role_code = 'skill_alert_service'
           AND r.deleted_at IS NULL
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
        INSERT INTO iam_user_role (
            tenant_id, user_id, role_id, grant_source, grant_reason,
            status, remark
        )
        SELECT 1, u.id, r.id, 'migrate',
               'Skill run alert monitor', 'active',
               'Created by portal migration 0035'
          FROM iam_user u
          JOIN iam_role r
            ON r.tenant_id = 1
           AND r.role_code = 'skill_alert_service'
           AND r.deleted_at IS NULL
         WHERE u.username = 'xiaohui-bot'
           AND u.deleted_at IS NULL
           AND u.status = 'active'
           AND NOT EXISTS (
               SELECT 1 FROM iam_user_role ur
                WHERE ur.tenant_id = 1
                  AND ur.user_id = u.id
                  AND ur.role_id = r.id
                  AND ur.deleted_at IS NULL
           )
        """
    )
    op.execute(
        """
        UPDATE iam_user_tenant ut
           SET perm_version = perm_version + 1,
               updated_at = now()
          FROM iam_user u
         WHERE ut.user_id = u.id
           AND ut.tenant_id = 1
           AND u.username = 'xiaohui-bot'
           AND ut.deleted_at IS NULL
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DELETE FROM iam_user_role ur
         USING iam_role r
         WHERE ur.tenant_id = 1
           AND ur.role_id = r.id
           AND r.tenant_id = 1
           AND r.role_code = 'skill_alert_service'
        """
    )
    op.execute(
        """
        DELETE FROM iam_role_permission rp
         USING iam_role r
         WHERE rp.tenant_id = 1
           AND rp.role_id = r.id
           AND r.tenant_id = 1
           AND r.role_code = 'skill_alert_service'
        """
    )
    op.execute(
        """
        DELETE FROM iam_role
         WHERE tenant_id = 1
           AND role_code = 'skill_alert_service'
           AND NOT EXISTS (
               SELECT 1 FROM iam_user_role ur
                WHERE ur.role_id = iam_role.id AND ur.deleted_at IS NULL
           )
        """
    )
