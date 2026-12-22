"""Separate global account type from tenant-local membership identity."""
from __future__ import annotations

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE iam_user DROP CONSTRAINT IF EXISTS ck_iam_user_type")
    op.execute(
        """
        UPDATE iam_user
           SET user_type = CASE
               WHEN user_type = 'system' THEN 'system'
               WHEN user_type = 'api' THEN 'api'
               ELSE 'person'
           END
        """
    )
    op.execute("ALTER TABLE iam_user ALTER COLUMN user_type SET DEFAULT 'person'")
    op.execute(
        """
        ALTER TABLE iam_user
        ADD CONSTRAINT ck_iam_user_type
        CHECK (user_type IN ('person', 'system', 'api'))
        """
    )
    op.execute(
        """
        ALTER TABLE iam_user_tenant
        ADD COLUMN IF NOT EXISTS membership_type varchar(32)
        NOT NULL DEFAULT 'employee'
        """
    )
    op.execute(
        """
        UPDATE iam_user_tenant ut
           SET membership_type = CASE
               WHEN iu.user_type = 'system' THEN 'service'
               WHEN iu.user_type = 'api' THEN 'service'
               ELSE 'employee'
           END
          FROM iam_user iu
         WHERE iu.id = ut.user_id
        """
    )
    op.execute(
        """
        ALTER TABLE iam_user_tenant
        DROP CONSTRAINT IF EXISTS ck_iam_user_tenant_membership_type
        """
    )
    op.execute(
        """
        ALTER TABLE iam_user_tenant
        ADD CONSTRAINT ck_iam_user_tenant_membership_type
        CHECK (membership_type IN ('guest', 'employee', 'supplier', 'service'))
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_iam_user_tenant_membership
        ON iam_user_tenant (tenant_id, membership_type, status)
        WHERE deleted_at IS NULL
        """
    )
    op.execute(
        """
        UPDATE iam_user
           SET user_type = 'system',
               updated_at = now()
         WHERE deleted_at IS NULL
           AND username IN ('xiaohui-bot', 'testuser')
        """
    )
    op.execute(
        """
        UPDATE iam_user_tenant ut
           SET membership_type = 'service',
               updated_at = now()
          FROM iam_user iu
         WHERE iu.id = ut.user_id
           AND iu.username IN ('xiaohui-bot', 'testuser')
           AND ut.deleted_at IS NULL
        """
    )
    op.execute(
        """
        UPDATE iam_user
           SET status = 'disabled',
               updated_at = now()
         WHERE username = 'testuser'
           AND deleted_at IS NULL
        """
    )


def downgrade() -> None:
    op.execute("ALTER TABLE iam_user DROP CONSTRAINT IF EXISTS ck_iam_user_type")
    op.execute(
        """
        UPDATE iam_user
           SET user_type = CASE
               WHEN user_type = 'person' THEN 'internal'
               ELSE user_type
           END
        """
    )
    op.execute("ALTER TABLE iam_user ALTER COLUMN user_type SET DEFAULT 'internal'")
    op.execute(
        """
        ALTER TABLE iam_user
        ADD CONSTRAINT ck_iam_user_type
        CHECK (user_type IN ('internal', 'external', 'supplier', 'system', 'api'))
        """
    )
    op.execute(
        "DROP INDEX IF EXISTS idx_iam_user_tenant_membership"
    )
    op.execute(
        "ALTER TABLE iam_user_tenant DROP CONSTRAINT IF EXISTS ck_iam_user_tenant_membership_type"
    )
    op.execute("ALTER TABLE iam_user_tenant DROP COLUMN IF EXISTS membership_type")
