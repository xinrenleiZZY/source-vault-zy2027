"""Add organization-join requests and approval-center permissions."""
from __future__ import annotations

from alembic import op

revision = "0030"
down_revision = "0029"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS iam_org_join_request (
            id                       bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            tenant_id                bigint NOT NULL REFERENCES iam_tenant(id),
            user_id                  bigint NOT NULL REFERENCES iam_user(id),
            org_id                   bigint NOT NULL REFERENCES iam_org(id),
            status                   varchar(32) NOT NULL DEFAULT 'pending',
            assigned_approver_user_id bigint NULL REFERENCES iam_user(id),
            decided_by               bigint NULL REFERENCES iam_user(id),
            reason                   varchar(500),
            decision_comment         varchar(500),
            requested_at             timestamptz NOT NULL DEFAULT now(),
            decided_at               timestamptz NULL,
            updated_at               timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT ck_iam_org_join_status CHECK (
                status IN ('pending', 'approved', 'rejected', 'cancelled')
            )
        )
        """
    )
    op.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS uk_iam_org_join_pending
        ON iam_org_join_request (tenant_id, user_id, org_id)
        WHERE status = 'pending'
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_iam_org_join_approver
        ON iam_org_join_request (
            tenant_id, assigned_approver_user_id, status, requested_at
        )
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_iam_org_join_applicant
        ON iam_org_join_request (
            tenant_id, user_id, status, requested_at DESC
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
            (0, 'portal:approval:read', '访问审批中心', 'menu',
             'approval-center', 'approval-center', 'read', true, 'enabled'),
            (0, 'iam:org:join:read', '查看我的组织和可加入组织', 'api',
             'iam', 'org-join', 'read', true, 'enabled'),
            (0, 'iam:org:join:request', '申请加入组织', 'api',
             'iam', 'org-join', 'request', true, 'enabled'),
            (0, 'iam:org:join:approve', '审批加入组织申请', 'api',
             'iam', 'org-join', 'approve', true, 'enabled')
        ON CONFLICT (code) WHERE deleted_at IS NULL DO UPDATE SET
            perm_name = EXCLUDED.perm_name,
            status = 'enabled',
            updated_at = now()
        """
    )
    # Everyone with an active tenant role can open the approval center and
    # request membership in another organization in the current tenant.
    op.execute(
        """
        INSERT INTO iam_role_permission (
            tenant_id, role_id, permission_id, effect, granted_at
        )
        SELECT r.tenant_id, r.id, p.id, 'allow', now()
          FROM iam_role r
          JOIN iam_permission p ON p.code IN (
              'portal:approval:read',
              'iam:org:join:read',
              'iam:org:join:request'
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
    # Existing organization managers and the standard management roles become
    # default approvers for organization-join requests.
    op.execute(
        """
        INSERT INTO iam_role_permission (
            tenant_id, role_id, permission_id, effect, granted_at
        )
        SELECT r.tenant_id, r.id, p.id, 'allow', now()
          FROM iam_role r
          JOIN iam_permission p ON p.code = 'iam:org:join:approve'
         WHERE r.deleted_at IS NULL
           AND r.status = 'enabled'
           AND (
               r.role_code IN ('admin_01', 'gm', 'executive')
               OR EXISTS (
                   SELECT 1
                     FROM iam_role_permission manage_rp
                     JOIN iam_permission manage_p
                       ON manage_p.id = manage_rp.permission_id
                    WHERE manage_rp.tenant_id = r.tenant_id
                      AND manage_rp.role_id = r.id
                      AND manage_rp.effect = 'allow'
                      AND manage_rp.deleted_at IS NULL
                      AND manage_p.code = 'iam:org:manage'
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


def downgrade() -> None:
    op.execute(
        """
        DELETE FROM iam_role_permission rp
         USING iam_permission p
         WHERE rp.permission_id = p.id
           AND p.code IN (
               'portal:approval:read',
               'iam:org:join:read',
               'iam:org:join:request',
               'iam:org:join:approve'
           )
        """
    )
    op.execute(
        """
        DELETE FROM iam_permission
         WHERE code IN (
             'portal:approval:read',
             'iam:org:join:read',
             'iam:org:join:request',
             'iam:org:join:approve'
         )
        """
    )
    op.execute("DROP TABLE IF EXISTS iam_org_join_request")
