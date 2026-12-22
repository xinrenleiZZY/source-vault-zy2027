"""Add user data-scope overrides and object grants."""
from __future__ import annotations

from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE iam_user_data_scope (
            id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            tenant_id      bigint NOT NULL REFERENCES iam_tenant(id),
            user_id        bigint NOT NULL REFERENCES iam_user(id),
            resource_code  varchar(128) NOT NULL DEFAULT '*',
            scope_type     varchar(32) NOT NULL DEFAULT 'self',
            org_ids        jsonb NOT NULL DEFAULT '[]'::jsonb,
            include_self   boolean NOT NULL DEFAULT false,
            effect         varchar(16) NOT NULL DEFAULT 'allow',
            effective_from timestamptz NOT NULL DEFAULT now(),
            effective_to   timestamptz NULL,
            field_mask     jsonb NOT NULL DEFAULT '{}'::jsonb,
            created_by     bigint NULL,
            created_at     timestamptz NOT NULL DEFAULT now(),
            updated_by     bigint NULL,
            updated_at     timestamptz NOT NULL DEFAULT now(),
            deleted_at     timestamptz NULL,
            CONSTRAINT ck_iam_user_data_scope_type CHECK (
                scope_type IN (
                    'self', 'department', 'department_tree',
                    'custom', 'tenant', 'all'
                )
            ),
            CONSTRAINT ck_iam_user_data_scope_effect CHECK (
                effect IN ('allow', 'deny')
            ),
            CONSTRAINT ck_iam_user_data_scope_orgids CHECK (
                jsonb_typeof(org_ids) = 'array'
            ),
            CONSTRAINT ck_iam_user_data_scope_custom CHECK (
                scope_type <> 'custom' OR jsonb_array_length(org_ids) > 0
            ),
            CONSTRAINT ck_iam_user_data_scope_period CHECK (
                effective_to IS NULL OR effective_to > effective_from
            )
        )
        """
    )
    op.execute(
        """
        CREATE UNIQUE INDEX uk_iam_user_data_scope
        ON iam_user_data_scope (
            tenant_id, user_id, resource_code, effect
        )
        WHERE deleted_at IS NULL
        """
    )
    op.execute(
        """
        CREATE INDEX idx_iam_user_data_scope_lookup
        ON iam_user_data_scope (tenant_id, user_id, resource_code)
        WHERE deleted_at IS NULL
        """
    )
    op.execute(
        """
        CREATE INDEX idx_iam_user_data_scope_orgids
        ON iam_user_data_scope USING gin (org_ids)
        """
    )

    op.execute(
        """
        CREATE TABLE iam_object_grant (
            id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            tenant_id      bigint NOT NULL REFERENCES iam_tenant(id),
            resource_code  varchar(128) NOT NULL,
            object_id      varchar(256) NOT NULL,
            subject_type   varchar(16) NOT NULL,
            subject_id     bigint NOT NULL,
            action_code    varchar(64) NOT NULL,
            effect         varchar(16) NOT NULL DEFAULT 'allow',
            effective_from timestamptz NOT NULL DEFAULT now(),
            effective_to   timestamptz NULL,
            created_by     bigint NULL,
            created_at     timestamptz NOT NULL DEFAULT now(),
            updated_by     bigint NULL,
            updated_at     timestamptz NOT NULL DEFAULT now(),
            deleted_at     timestamptz NULL,
            CONSTRAINT ck_iam_object_grant_subject CHECK (
                subject_type IN ('user', 'role')
            ),
            CONSTRAINT ck_iam_object_grant_effect CHECK (
                effect IN ('allow', 'deny')
            ),
            CONSTRAINT ck_iam_object_grant_period CHECK (
                effective_to IS NULL OR effective_to > effective_from
            )
        )
        """
    )
    op.execute(
        """
        CREATE UNIQUE INDEX uk_iam_object_grant
        ON iam_object_grant (
            tenant_id, resource_code, object_id,
            subject_type, subject_id, action_code
        )
        WHERE deleted_at IS NULL
        """
    )
    op.execute(
        """
        CREATE INDEX idx_iam_object_grant_subject
        ON iam_object_grant (
            tenant_id, resource_code, subject_type,
            subject_id, action_code
        )
        WHERE deleted_at IS NULL
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS iam_object_grant")
    op.execute("DROP TABLE IF EXISTS iam_user_data_scope")
