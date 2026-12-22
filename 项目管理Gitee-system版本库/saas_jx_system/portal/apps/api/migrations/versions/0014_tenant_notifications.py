"""Tenantize notification inboxes and add announcement delivery."""
from __future__ import annotations

from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE notifications
        ADD COLUMN IF NOT EXISTS tenant_id bigint NOT NULL DEFAULT 1
        """
    )
    op.execute("UPDATE notifications SET tenant_id = 1 WHERE tenant_id IS NULL")
    op.execute("ALTER TABLE notifications DROP CONSTRAINT IF EXISTS notifications_pkey")
    op.execute(
        """
        ALTER TABLE notifications
        ADD CONSTRAINT notifications_pkey
        PRIMARY KEY (tenant_id, username, id)
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_notifications_tenant_username_created
        ON notifications (tenant_id, username, created_at DESC)
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS portal_announcement (
            id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            tenant_id      bigint NOT NULL REFERENCES iam_tenant(id),
            title          varchar(300) NOT NULL,
            content        text NULL,
            type           varchar(20) NOT NULL DEFAULT 'info',
            href           varchar(1000) NULL,
            audience_type  varchar(32) NOT NULL,
            audience_meta  jsonb NOT NULL DEFAULT '{}'::jsonb,
            status         varchar(20) NOT NULL DEFAULT 'sent',
            created_by     bigint NULL,
            created_at     timestamptz NOT NULL DEFAULT now(),
            sent_at        timestamptz NULL,
            CONSTRAINT ck_portal_announcement_type
                CHECK (type IN ('info', 'success', 'warning', 'error')),
            CONSTRAINT ck_portal_announcement_audience
                CHECK (audience_type IN ('tenant_members', 'users')),
            CONSTRAINT ck_portal_announcement_status
                CHECK (status IN ('sent', 'revoked'))
        )
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_portal_announcement_tenant_created
        ON portal_announcement (tenant_id, created_at DESC)
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS portal_announcement_recipient (
            announcement_id  bigint NOT NULL
                             REFERENCES portal_announcement(id) ON DELETE CASCADE,
            user_id          bigint NOT NULL
                             REFERENCES iam_user(id) ON DELETE CASCADE,
            tenant_id        bigint NOT NULL REFERENCES iam_tenant(id),
            notification_id  varchar(200) NOT NULL,
            created_at       timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (announcement_id, user_id)
        )
        """
    )
    op.execute(
        """
        INSERT INTO iam_permission (
            tenant_id, code, perm_name, perm_type, module_code,
            resource_code, action_code, is_system, status, description
        )
        SELECT 0, 'portal:notification:send', '发送租户公告', 'api',
               'portal', 'notification', 'send', true, 'enabled',
               '向当前租户成员或指定账号发送站内公告'
        WHERE NOT EXISTS (
            SELECT 1 FROM iam_permission
             WHERE code = 'portal:notification:send' AND deleted_at IS NULL
        )
        """
    )
    op.execute(
        """
        INSERT INTO iam_role_permission (
            tenant_id, role_id, permission_id, effect, granted_at, remark
        )
        SELECT 1, r.id, p.id, 'allow', now(), 'V1 tenant announcement sender'
          FROM iam_role r
          JOIN iam_permission p
            ON p.deleted_at IS NULL
           AND p.code = 'portal:notification:send'
         WHERE r.tenant_id = 1
           AND r.role_code = 'gm'
           AND r.deleted_at IS NULL
           AND NOT EXISTS (
               SELECT 1 FROM iam_role_permission rp
                WHERE rp.role_id = r.id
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
         WHERE tenant_id = 1
           AND deleted_at IS NULL
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS portal_announcement_recipient")
    op.execute("DROP TABLE IF EXISTS portal_announcement")
    op.execute("DROP INDEX IF EXISTS ix_notifications_tenant_username_created")
    op.execute("ALTER TABLE notifications DROP CONSTRAINT IF EXISTS notifications_pkey")
    op.execute(
        "ALTER TABLE notifications ADD CONSTRAINT notifications_pkey PRIMARY KEY (username, id)"
    )
    op.execute("ALTER TABLE notifications DROP COLUMN IF EXISTS tenant_id")
