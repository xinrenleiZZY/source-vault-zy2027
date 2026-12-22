"""Register Skill center permissions used by the portal integration."""
from __future__ import annotations

from alembic import op

revision = "0034"
down_revision = "0033"
branch_labels = None
depends_on = None


PERMISSIONS = (
    (
        "hzx_skill:overview:read",
        "Skill 管理仪表盘查看",
        "menu",
        "hzx_skill",
        "overview",
        "read",
    ),
    (
        "hzx_skill:skill:read",
        "Skill 信息查看",
        "menu",
        "hzx_skill",
        "skill",
        "read",
    ),
    (
        "hzx_skill:skill:execute",
        "Skill 启动",
        "button",
        "hzx_skill",
        "skill",
        "execute",
    ),
    (
        "hzx_skill:run_history:read",
        "Skill 运行记录查看",
        "menu",
        "hzx_skill",
        "run_history",
        "read",
    ),
    (
        "hzx_skill:change_history:read",
        "Skill 修改记录查看",
        "menu",
        "hzx_skill",
        "change_history",
        "read",
    ),
)


def upgrade() -> None:
    values = ",\n".join(
        f"(0, '{code}', '{name}', '{perm_type}', "
        f"'{module}', '{resource}', '{action}', true, 'enabled')"
        for code, name, perm_type, module, resource, action in PERMISSIONS
    )
    op.execute(
        f"""
        INSERT INTO iam_permission (
            tenant_id, code, perm_name, perm_type, module_code,
            resource_code, action_code, is_system, status
        )
        VALUES
        {values}
        ON CONFLICT (code) WHERE deleted_at IS NULL DO UPDATE SET
            perm_name = EXCLUDED.perm_name,
            perm_type = EXCLUDED.perm_type,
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
           AND status = 'active'
        """
    )


def downgrade() -> None:
    codes = ", ".join(f"'{item[0]}'" for item in PERMISSIONS)
    op.execute(
        f"""
        DELETE FROM iam_role_permission rp
         USING iam_permission p
         WHERE rp.permission_id = p.id
           AND p.code IN ({codes})
        """
    )
    op.execute(
        f"""
        DELETE FROM iam_permission
         WHERE code IN ({codes})
        """
    )
