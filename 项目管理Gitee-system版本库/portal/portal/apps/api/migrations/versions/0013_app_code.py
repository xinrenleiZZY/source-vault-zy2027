"""Add a stable application code for permission namespaces."""
from __future__ import annotations

from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE apps ADD COLUMN IF NOT EXISTS app_code varchar(64)")
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint WHERE conname = 'ck_apps_app_code_format'
            ) THEN
                ALTER TABLE apps
                ADD CONSTRAINT ck_apps_app_code_format
                CHECK (
                    app_code IS NULL
                    OR app_code ~ '^[a-z][a-z0-9_-]{0,63}$'
                );
            END IF;
        END $$;
        """
    )
    op.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS uk_apps_app_code
        ON apps (lower(app_code))
        WHERE app_code IS NOT NULL
        """
    )
    op.execute(
        """
        COMMENT ON COLUMN apps.app_code
        IS '第三方应用稳定编码；作为权限点命名空间，全局唯一'
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uk_apps_app_code")
    op.execute(
        "ALTER TABLE apps DROP CONSTRAINT IF EXISTS ck_apps_app_code_format"
    )
    op.execute("ALTER TABLE apps DROP COLUMN IF EXISTS app_code")
