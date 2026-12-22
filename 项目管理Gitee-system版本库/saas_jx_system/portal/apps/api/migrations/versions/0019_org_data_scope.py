"""Add organization tree and role data scopes."""
from __future__ import annotations

from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS iam_org (
            id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            tenant_id   bigint NOT NULL REFERENCES iam_tenant(id),
            parent_id   bigint NULL REFERENCES iam_org(id),
            code        varchar(64) NOT NULL,
            name        varchar(100) NOT NULL,
            org_type    varchar(32) NOT NULL DEFAULT 'department',
            path        varchar(1000) NOT NULL DEFAULT '/',
            depth       integer NOT NULL DEFAULT 1,
            sort_order  integer NOT NULL DEFAULT 0,
            status      varchar(16) NOT NULL DEFAULT 'enabled',
            created_by  bigint NULL,
            created_at  timestamptz NOT NULL DEFAULT now(),
            updated_by  bigint NULL,
            updated_at  timestamptz NOT NULL DEFAULT now(),
            deleted_at  timestamptz NULL,
            CONSTRAINT ck_iam_org_status
                CHECK (status IN ('enabled', 'disabled')),
            CONSTRAINT ck_iam_org_depth CHECK (depth >= 1)
        )
        """
    )
    op.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS uk_iam_org_code
        ON iam_org (tenant_id, lower(code))
        WHERE deleted_at IS NULL
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_iam_org_tenant_parent
        ON iam_org (tenant_id, parent_id)
        WHERE deleted_at IS NULL
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS iam_user_org (
            id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            tenant_id   bigint NOT NULL REFERENCES iam_tenant(id),
            user_id     bigint NOT NULL REFERENCES iam_user(id),
            org_id      bigint NOT NULL REFERENCES iam_org(id),
            is_primary  boolean NOT NULL DEFAULT false,
            created_by  bigint NULL,
            created_at  timestamptz NOT NULL DEFAULT now(),
            deleted_at  timestamptz NULL
        )
        """
    )
    op.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS uk_iam_user_org
        ON iam_user_org (tenant_id, user_id, org_id)
        WHERE deleted_at IS NULL
        """
    )
    op.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS uk_iam_user_primary_org
        ON iam_user_org (tenant_id, user_id)
        WHERE deleted_at IS NULL AND is_primary
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS iam_role_data_scope (
            id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            tenant_id      bigint NOT NULL REFERENCES iam_tenant(id),
            role_id        bigint NOT NULL REFERENCES iam_role(id),
            resource_code  varchar(128) NOT NULL DEFAULT '*',
            scope_type     varchar(32) NOT NULL DEFAULT 'self',
            field_mask     jsonb NOT NULL DEFAULT '{}'::jsonb,
            created_by     bigint NULL,
            created_at     timestamptz NOT NULL DEFAULT now(),
            updated_by     bigint NULL,
            updated_at     timestamptz NOT NULL DEFAULT now(),
            deleted_at     timestamptz NULL,
            CONSTRAINT ck_iam_role_data_scope_type
                CHECK (
                    scope_type IN (
                        'self', 'department', 'department_tree', 'tenant', 'all'
                    )
                )
        )
        """
    )
    op.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS uk_iam_role_data_scope
        ON iam_role_data_scope (tenant_id, role_id, resource_code)
        WHERE deleted_at IS NULL
        """
    )
    op.execute(
        """
        INSERT INTO iam_permission (
            tenant_id, code, perm_name, perm_type, module_code,
            resource_code, action_code, is_system, status
        )
        VALUES
            (0, 'iam:org:read', '组织架构查看', 'api', 'iam', 'org', 'read', true, 'enabled'),
            (0, 'iam:org:manage', '组织架构管理', 'api', 'iam', 'org', 'manage', true, 'enabled'),
            (0, 'iam:data-scope:read', '数据范围查看', 'api', 'iam', 'data-scope', 'read', true, 'enabled'),
            (0, 'iam:data-scope:assign', '数据范围配置', 'api', 'iam', 'data-scope', 'assign', true, 'enabled')
        ON CONFLICT (code) WHERE deleted_at IS NULL DO UPDATE SET
            perm_name = EXCLUDED.perm_name,
            status = 'enabled',
            updated_at = now()
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DELETE FROM iam_permission
        WHERE code IN (
            'iam:org:read', 'iam:org:manage',
            'iam:data-scope:read', 'iam:data-scope:assign'
        )
        """
    )
    op.execute("DROP TABLE IF EXISTS iam_role_data_scope")
    op.execute("DROP TABLE IF EXISTS iam_user_org")
    op.execute("DROP TABLE IF EXISTS iam_org")
