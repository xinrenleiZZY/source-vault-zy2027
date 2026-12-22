"""Add guest/supplier roles and tenant-local account upgrade requests."""
from __future__ import annotations

from alembic import op
from sqlalchemy import text

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    for code, name, permission_type, module, resource, action, description in [
        (
            "iam:account-upgrade:request",
            "申请账户认证",
            "api",
            "iam",
            "account-upgrade",
            "request",
            "访客提交员工或供应商认证申请",
        ),
        (
            "iam:account-upgrade:read",
            "查看账户认证申请",
            "api",
            "iam",
            "account-upgrade",
            "read",
            "查看当前租户账户认证申请",
        ),
        (
            "iam:account-upgrade:approve",
            "审批账户认证申请",
            "api",
            "iam",
            "account-upgrade",
            "approve",
            "审批当前租户员工或供应商认证申请",
        ),
    ]:
        bind.execute(
            text(
                """
                INSERT INTO iam_permission (
                    tenant_id, code, perm_name, perm_type, module_code,
                    resource_code, action_code, is_system, status, description
                )
                SELECT 0, :code, :name, :permission_type, :module,
                       :resource, :action, true, 'enabled', :description
                WHERE NOT EXISTS (
                    SELECT 1 FROM iam_permission
                     WHERE code = :code AND deleted_at IS NULL
                )
                """
            ),
            {
                "code": code,
                "name": name,
                "permission_type": permission_type,
                "module": module,
                "resource": resource,
                "action": action,
                "description": description,
            },
        )

    for code, name, role_type, description in [
        ("guest", "访客", "system", "外部访客；仅门户应用与通知只读"),
        ("supplier", "供应商", "business", "已认证供应商；继承访客功能权限"),
    ]:
        bind.execute(
            text(
                """
                INSERT INTO iam_role (
                    tenant_id, role_code, role_name, role_type, scope_level,
                    is_system, is_assignable, sort_order, status, description
                )
                SELECT 1, :code, :name, :role_type, 'tenant',
                       true, true,
                       CASE WHEN :code = 'guest' THEN 90 ELSE 91 END,
                       'enabled', :description
                WHERE NOT EXISTS (
                    SELECT 1 FROM iam_role
                     WHERE tenant_id = 1
                       AND deleted_at IS NULL
                       AND (role_code = :code OR role_name = :name)
                )
                """
            ),
            {
                "code": code,
                "name": name,
                "role_type": role_type,
                "description": description,
            },
        )

    bind.execute(
        text(
            """
            INSERT INTO iam_role_permission (
                tenant_id, role_id, permission_id, effect, granted_at, remark
            )
            SELECT 1, r.id, p.id, 'allow', now(), 'V1 guest baseline'
              FROM iam_role r
              JOIN iam_permission p
                ON p.deleted_at IS NULL
               AND p.status = 'enabled'
             WHERE r.tenant_id = 1
               AND r.role_code = 'guest'
               AND r.deleted_at IS NULL
               AND p.code IN (
                   'iam:profile:read',
                   'iam:profile:update',
                   'iam:account-upgrade:request',
                   'portal:app:read',
                   'portal:notification:read'
               )
               AND NOT EXISTS (
                   SELECT 1
                     FROM iam_role_permission rp
                    WHERE rp.role_id = r.id
                      AND rp.permission_id = p.id
                      AND rp.deleted_at IS NULL
               )
            """
        )
    )
    bind.execute(
        text(
            """
            INSERT INTO iam_role_permission (
                tenant_id, role_id, permission_id, effect, granted_at, remark
            )
            SELECT 1, r.id, p.id, 'allow', now(), 'V1 account approver'
              FROM iam_role r
              JOIN iam_permission p
                ON p.deleted_at IS NULL
               AND p.code IN (
                   'iam:account-upgrade:read',
                   'iam:account-upgrade:approve'
               )
             WHERE r.tenant_id = 1
               AND r.role_code IN ('admin', 'executive', 'gm')
               AND r.deleted_at IS NULL
               AND NOT EXISTS (
                   SELECT 1
                     FROM iam_role_permission rp
                    WHERE rp.role_id = r.id
                      AND rp.permission_id = p.id
                      AND rp.deleted_at IS NULL
               )
            """
        )
    )
    bind.execute(
        text(
            """
            INSERT INTO iam_role_permission (
                tenant_id, role_id, permission_id, effect, granted_at, remark
            )
            SELECT 1, r.id, p.id, 'allow', now(), 'V1 employee request access'
              FROM iam_role r
              JOIN iam_permission p
                ON p.deleted_at IS NULL
               AND p.code = 'iam:account-upgrade:request'
             WHERE r.tenant_id = 1
               AND r.role_code IN ('user', 'supplier')
               AND r.deleted_at IS NULL
               AND NOT EXISTS (
                   SELECT 1
                     FROM iam_role_permission rp
                    WHERE rp.role_id = r.id
                      AND rp.permission_id = p.id
                      AND rp.deleted_at IS NULL
               )
            """
        )
    )

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS iam_account_upgrade_request (
            id                         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            tenant_id                  bigint NOT NULL REFERENCES iam_tenant(id),
            user_id                    bigint NOT NULL REFERENCES iam_user(id),
            requested_membership_type  varchar(32) NOT NULL,
            status                     varchar(32) NOT NULL DEFAULT 'pending',
            assigned_approver_user_id  bigint NULL REFERENCES iam_user(id),
            decided_by                 bigint NULL REFERENCES iam_user(id),
            reason                     varchar(500) NULL,
            decision_comment           varchar(500) NULL,
            requested_at               timestamptz NOT NULL DEFAULT now(),
            decided_at                 timestamptz NULL,
            created_at                 timestamptz NOT NULL DEFAULT now(),
            updated_at                 timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT ck_account_upgrade_type
                CHECK (requested_membership_type IN ('employee', 'supplier')),
            CONSTRAINT ck_account_upgrade_status
                CHECK (status IN ('pending', 'approved', 'rejected', 'cancelled'))
        )
        """
    )
    op.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS uk_account_upgrade_pending
        ON iam_account_upgrade_request (tenant_id, user_id)
        WHERE status = 'pending'
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_account_upgrade_approver
        ON iam_account_upgrade_request (
            tenant_id, assigned_approver_user_id, status, requested_at
        )
        """
    )

    # Existing human memberships are employees and retain the baseline role.
    bind.execute(
        text(
            """
            INSERT INTO iam_user_role (
                tenant_id, user_id, role_id, grant_source, status, granted_at, remark
            )
            SELECT ut.tenant_id, ut.user_id, ur.id, 'migrate', 'active', now(),
                   'P1 baseline employee role'
              FROM iam_user_tenant ut
              JOIN iam_user iu ON iu.id = ut.user_id
              JOIN iam_role ur
                ON ur.tenant_id = ut.tenant_id
               AND ur.role_code = 'user'
               AND ur.deleted_at IS NULL
             WHERE ut.deleted_at IS NULL
               AND ut.status = 'active'
               AND ut.membership_type = 'employee'
               AND iu.user_type = 'person'
               AND iu.deleted_at IS NULL
               AND NOT EXISTS (
                   SELECT 1 FROM iam_user_role x
                    WHERE x.tenant_id = ut.tenant_id
                      AND x.user_id = ut.user_id
                      AND x.role_id = ur.id
                      AND x.deleted_at IS NULL
               )
            """
        )
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS iam_account_upgrade_request")
