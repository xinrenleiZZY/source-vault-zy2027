"""Add cross-tenant join requests and navigation permissions."""
from __future__ import annotations

from alembic import op

revision = "0032"
down_revision = "0031"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS iam_tenant_join_request (
            id                       bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            source_tenant_id         bigint NOT NULL REFERENCES iam_tenant(id),
            target_tenant_id         bigint NOT NULL REFERENCES iam_tenant(id),
            user_id                  bigint NOT NULL REFERENCES iam_user(id),
            status                   varchar(32) NOT NULL DEFAULT 'pending',
            assigned_approver_user_id bigint NULL REFERENCES iam_user(id),
            decided_by               bigint NULL REFERENCES iam_user(id),
            reason                   varchar(500),
            decision_comment         varchar(500),
            requested_at             timestamptz NOT NULL DEFAULT now(),
            decided_at               timestamptz NULL,
            updated_at               timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT ck_iam_tenant_join_status CHECK (
                status IN ('pending', 'approved', 'rejected', 'cancelled')
            ),
            CONSTRAINT ck_iam_tenant_join_target CHECK (
                source_tenant_id <> target_tenant_id
            )
        )
        """
    )
    op.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS uk_iam_tenant_join_pending
        ON iam_tenant_join_request (user_id, target_tenant_id)
        WHERE status = 'pending'
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_iam_tenant_join_approver
        ON iam_tenant_join_request (
            target_tenant_id, assigned_approver_user_id, status, requested_at
        )
        """
    )
    op.execute(
        """
        INSERT INTO iam_permission (
            tenant_id, code, perm_name, perm_type, module_code,
            resource_code, action_code, is_system, status
        )
        VALUES
            (0, 'iam:tenant:join:read', '查看我的租户和可加入租户',
             'api', 'iam', 'tenant-join', 'read', true, 'enabled'),
            (0, 'iam:tenant:join:request', '申请加入租户',
             'api', 'iam', 'tenant-join', 'request', true, 'enabled'),
            (0, 'iam:tenant:join:approve', '审批加入租户申请',
             'api', 'iam', 'tenant-join', 'approve', true, 'enabled')
        ON CONFLICT (code) WHERE deleted_at IS NULL DO UPDATE SET
            perm_name = EXCLUDED.perm_name,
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
              'iam:tenant:join:read',
              'iam:tenant:join:request'
          )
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
          JOIN iam_permission p ON p.code = 'iam:tenant:join:approve'
         WHERE r.deleted_at IS NULL
           AND r.status = 'enabled'
           AND (
               r.role_code IN ('admin', 'admin_01')
               OR EXISTS (
                   SELECT 1 FROM iam_role_permission manage_rp
                   JOIN iam_permission manage_p
                     ON manage_p.id = manage_rp.permission_id
                    WHERE manage_rp.tenant_id = r.tenant_id
                      AND manage_rp.role_id = r.id
                      AND manage_rp.effect = 'allow'
                      AND manage_rp.deleted_at IS NULL
                      AND manage_p.code = 'iam:tenant:manage'
                      AND manage_p.deleted_at IS NULL
               )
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
    op.execute(
        """
        DELETE FROM iam_role_permission rp
         USING iam_permission p
         WHERE rp.permission_id = p.id
           AND p.code IN (
               'iam:tenant:join:read',
               'iam:tenant:join:request',
               'iam:tenant:join:approve'
           )
        """
    )
    op.execute(
        """
        DELETE FROM iam_permission
         WHERE code IN (
             'iam:tenant:join:read',
             'iam:tenant:join:request',
             'iam:tenant:join:approve'
         )
        """
    )
    op.execute("DROP TABLE IF EXISTS iam_tenant_join_request")
