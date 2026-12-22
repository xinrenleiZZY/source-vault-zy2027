"""Add time-limited permission import approval exemptions."""
from __future__ import annotations

from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS iam_permission_import_exemption (
            id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            tenant_id      bigint NOT NULL REFERENCES iam_tenant(id),
            user_id        bigint NOT NULL REFERENCES iam_user(id),
            app_code       varchar(64) NULL,
            granted_by     bigint NULL REFERENCES iam_user(id),
            reason         varchar(500) NULL,
            starts_at      timestamptz NOT NULL DEFAULT now(),
            expires_at     timestamptz NOT NULL,
            revoked_at     timestamptz NULL,
            revoked_by     bigint NULL REFERENCES iam_user(id),
            created_at     timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT ck_permission_import_exemption_period
                CHECK (expires_at > starts_at),
            CONSTRAINT ck_permission_import_exemption_app_code
                CHECK (
                    app_code IS NULL
                    OR app_code ~ '^[a-z][a-z0-9_-]{0,63}$'
                )
        )
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_permission_import_exemption_user
        ON iam_permission_import_exemption (
            tenant_id, user_id, expires_at DESC
        )
        WHERE revoked_at IS NULL
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS iam_permission_import_exemption")
