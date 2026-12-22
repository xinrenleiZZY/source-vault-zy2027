"""Rename the base user role and add manager role hierarchy."""
from __future__ import annotations

from alembic import op

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        UPDATE iam_role
           SET role_code = 'employee',
               role_name = '普通员工',
               description = '普通员工基础权限',
               updated_at = now()
         WHERE role_code = 'user'
           AND deleted_at IS NULL
        """
    )
    op.execute(
        """
        INSERT INTO iam_role (
            tenant_id, role_code, role_name, role_type, scope_level,
            is_system, is_assignable, sort_order, status, description, remark
        )
        SELECT t.id, 'position_manager', '岗位负责人', 'business', 'org',
               false, true, 92, 'enabled',
               '在普通员工基础上增加岗位审批和岗位数据查看权限',
               '继承链：employee -> position_manager -> department_manager'
          FROM iam_tenant t
         WHERE t.deleted_at IS NULL
           AND NOT EXISTS (
               SELECT 1
                 FROM iam_role r
                WHERE r.tenant_id = t.id
                  AND r.role_code = 'position_manager'
                  AND r.deleted_at IS NULL
           )
        """
    )
    op.execute(
        """
        INSERT INTO iam_role (
            tenant_id, role_code, role_name, role_type, scope_level,
            is_system, is_assignable, sort_order, status, description, remark
        )
        SELECT t.id, 'department_manager', '部门主管', 'business', 'org',
               false, true, 93, 'enabled',
               '在岗位负责人基础上增加部门级管理权限',
               '继承链：employee -> position_manager -> department_manager'
          FROM iam_tenant t
         WHERE t.deleted_at IS NULL
           AND NOT EXISTS (
               SELECT 1
                 FROM iam_role r
                WHERE r.tenant_id = t.id
                  AND r.role_code = 'department_manager'
                  AND r.deleted_at IS NULL
           )
        """
    )
    op.execute(
        """
        INSERT INTO iam_role_inherit (
            tenant_id, role_id, inherits_role_id,
            include_permissions, include_resources
        )
        SELECT child.tenant_id, child.id, parent.id, true, false
          FROM iam_role child
          JOIN iam_role parent
            ON parent.tenant_id = child.tenant_id
           AND parent.role_code = 'employee'
           AND parent.deleted_at IS NULL
         WHERE child.role_code = 'position_manager'
           AND child.deleted_at IS NULL
           AND NOT EXISTS (
               SELECT 1
                 FROM iam_role_inherit edge
                WHERE edge.tenant_id = child.tenant_id
                  AND edge.role_id = child.id
                  AND edge.inherits_role_id = parent.id
                  AND edge.deleted_at IS NULL
           )
        """
    )
    op.execute(
        """
        INSERT INTO iam_role_inherit (
            tenant_id, role_id, inherits_role_id,
            include_permissions, include_resources
        )
        SELECT child.tenant_id, child.id, parent.id, true, false
          FROM iam_role child
          JOIN iam_role parent
            ON parent.tenant_id = child.tenant_id
           AND parent.role_code = 'position_manager'
           AND parent.deleted_at IS NULL
         WHERE child.role_code = 'department_manager'
           AND child.deleted_at IS NULL
           AND NOT EXISTS (
               SELECT 1
                 FROM iam_role_inherit edge
                WHERE edge.tenant_id = child.tenant_id
                  AND edge.role_id = child.id
                  AND edge.inherits_role_id = parent.id
                  AND edge.deleted_at IS NULL
           )
        """
    )
    op.execute(
        """
        INSERT INTO iam_role_data_scope (
            tenant_id, role_id, resource_code, scope_type, field_mask
        )
        SELECT r.tenant_id, r.id, '*',
               CASE r.role_code
                   WHEN 'employee' THEN 'self'
                   WHEN 'position_manager' THEN 'department'
                   WHEN 'department_manager' THEN 'department_tree'
               END,
               '{}'::jsonb
          FROM iam_role r
         WHERE r.deleted_at IS NULL
           AND r.role_code IN (
               'employee', 'position_manager', 'department_manager'
           )
           AND NOT EXISTS (
               SELECT 1
                 FROM iam_role_data_scope scope
                WHERE scope.tenant_id = r.tenant_id
                  AND scope.role_id = r.id
                  AND scope.resource_code = '*'
                  AND scope.deleted_at IS NULL
           )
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
        """
        DELETE FROM iam_role_data_scope scope
         USING iam_role role
         WHERE scope.role_id = role.id
           AND scope.tenant_id = role.tenant_id
           AND role.role_code IN (
               'employee', 'position_manager', 'department_manager'
           )
        """
    )
    op.execute(
        """
        DELETE FROM iam_role_inherit edge
         USING iam_role role
         WHERE edge.role_id = role.id
           AND edge.tenant_id = role.tenant_id
           AND role.role_code IN ('position_manager', 'department_manager')
        """
    )
    op.execute(
        "DELETE FROM iam_role WHERE role_code IN "
        "('position_manager', 'department_manager')"
    )
    op.execute(
        """
        UPDATE iam_role
           SET role_code = 'user',
               role_name = '普通用户',
               description = '默认角色，仅登录与个人功能',
               updated_at = now()
         WHERE role_code = 'employee'
           AND deleted_at IS NULL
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
