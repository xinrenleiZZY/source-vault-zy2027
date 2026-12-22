"""Add unified security policy and intervention cases."""
from __future__ import annotations

from alembic import op

revision = "0039"
down_revision = "0038"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS iam_security_policy (
            id                       bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            tenant_id                bigint NOT NULL REFERENCES iam_tenant(id),
            enforce_initial_password boolean NOT NULL DEFAULT true,
            password_min_length      integer NOT NULL DEFAULT 8,
            password_max_length      integer NOT NULL DEFAULT 24,
            password_expire_days     integer NULL,
            user_lock_failures       integer NOT NULL DEFAULT 5,
            ip_lock_failures         integer NOT NULL DEFAULT 20,
            user_lock_minutes        integer NOT NULL DEFAULT 15,
            ip_lock_minutes          integer NOT NULL DEFAULT 10,
            reminder_channels        jsonb NOT NULL DEFAULT '["banner","inbox"]'::jsonb,
            status                   varchar(20) NOT NULL DEFAULT 'enabled',
            created_at               timestamptz NOT NULL DEFAULT now(),
            created_by               bigint NULL,
            updated_at               timestamptz NOT NULL DEFAULT now(),
            updated_by               bigint NULL,
            CONSTRAINT uq_iam_security_policy_tenant UNIQUE (tenant_id),
            CONSTRAINT ck_iam_security_policy_status
                CHECK (status IN ('enabled', 'disabled')),
            CONSTRAINT ck_iam_security_policy_password_length
                CHECK (
                    password_min_length >= 8
                    AND password_max_length <= 24
                    AND password_min_length <= password_max_length
                ),
            CONSTRAINT ck_iam_security_policy_lock
                CHECK (
                    user_lock_failures >= 3
                    AND ip_lock_failures >= 5
                    AND user_lock_minutes >= 1
                    AND ip_lock_minutes >= 1
                )
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS iam_security_case (
            id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            case_no         varchar(64) NOT NULL UNIQUE,
            tenant_id       bigint NOT NULL DEFAULT 0,
            case_type       varchar(64) NOT NULL,
            severity        varchar(16) NOT NULL DEFAULT 'warning',
            target_type     varchar(32) NOT NULL,
            target_id       varchar(200) NOT NULL,
            target_label    varchar(200) NULL,
            reason          text NOT NULL,
            status          varchar(20) NOT NULL DEFAULT 'open',
            occurred_at     timestamptz NOT NULL DEFAULT now(),
            expires_at      timestamptz NULL,
            resolved_at     timestamptz NULL,
            resolved_by     bigint NULL,
            resolution      text NULL,
            metadata        jsonb NOT NULL DEFAULT '{}'::jsonb,
            created_at      timestamptz NOT NULL DEFAULT now(),
            updated_at      timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT ck_iam_security_case_target
                CHECK (target_type IN ('user', 'ip', 'session', 'system')),
            CONSTRAINT ck_iam_security_case_status
                CHECK (status IN ('open', 'resolved', 'expired')),
            CONSTRAINT ck_iam_security_case_severity
                CHECK (severity IN ('info', 'warning', 'error', 'critical'))
        )
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_iam_security_case_status_time
            ON iam_security_case (tenant_id, status, occurred_at DESC)
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_iam_security_case_target_open
            ON iam_security_case (case_type, target_type, target_id, status)
        """
    )
    op.execute(
        """
        INSERT INTO iam_permission (
            tenant_id, code, perm_name, perm_type, module_code,
            resource_code, action_code, is_system, status
        )
        VALUES
            (0, 'iam:security:read', '安全策略查看', 'menu',
             'iam', 'security', 'read', true, 'enabled'),
            (0, 'iam:security:manage', '安全策略管理', 'api',
             'iam', 'security', 'manage', true, 'enabled'),
            (0, 'iam:security:event:view', '安全事件查看', 'menu',
             'iam', 'security-event', 'view', true, 'enabled'),
            (0, 'iam:security:event:resolve', '安全事件处理', 'api',
             'iam', 'security-event', 'resolve', true, 'enabled'),
            (0, 'iam:security:lock:unlock', '登录锁定解封', 'api',
             'iam', 'security-lock', 'unlock', true, 'enabled')
        ON CONFLICT (code) WHERE deleted_at IS NULL DO UPDATE SET
            perm_name = EXCLUDED.perm_name,
            perm_type = EXCLUDED.perm_type,
            status = 'enabled',
            updated_at = now()
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DELETE FROM iam_permission
         WHERE code IN (
             'iam:security:read',
             'iam:security:manage',
             'iam:security:event:view',
             'iam:security:event:resolve',
             'iam:security:lock:unlock'
         )
        """
    )
    op.execute("DROP TABLE IF EXISTS iam_security_case")
    op.execute("DROP TABLE IF EXISTS iam_security_policy")
