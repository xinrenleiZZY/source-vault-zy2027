"""Support announcement drafts and archive state."""
from __future__ import annotations

from alembic import op

revision = "0049"
down_revision = "0048"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE portal_announcement
            ADD COLUMN IF NOT EXISTS archived_at timestamptz NULL,
            ADD COLUMN IF NOT EXISTS updated_at timestamptz NOT NULL DEFAULT now(),
            ADD COLUMN IF NOT EXISTS sync_feishu boolean NOT NULL DEFAULT false,
            ADD COLUMN IF NOT EXISTS feishu_sent_count integer NOT NULL DEFAULT 0,
            ADD COLUMN IF NOT EXISTS feishu_unbound_count integer NOT NULL DEFAULT 0,
            ADD COLUMN IF NOT EXISTS feishu_failed_count integer NOT NULL DEFAULT 0
        """
    )
    op.execute(
        """
        ALTER TABLE portal_announcement_recipient
            ADD COLUMN IF NOT EXISTS feishu_status varchar(32) NULL,
            ADD COLUMN IF NOT EXISTS feishu_message text NULL,
            ADD COLUMN IF NOT EXISTS feishu_sent_at timestamptz NULL
        """
    )
    op.execute(
        """
        ALTER TABLE portal_announcement
            DROP CONSTRAINT IF EXISTS ck_portal_announcement_status
        """
    )
    op.execute(
        """
        ALTER TABLE portal_announcement
            ADD CONSTRAINT ck_portal_announcement_status
            CHECK (status IN ('draft', 'sent', 'revoked', 'archived'))
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_portal_announcement_tenant_status
            ON portal_announcement (tenant_id, status, updated_at DESC)
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP INDEX IF EXISTS ix_portal_announcement_tenant_status
        """
    )
    op.execute(
        """
        UPDATE portal_announcement
           SET status = 'sent'
         WHERE status IN ('draft', 'archived')
        """
    )
    op.execute(
        """
        ALTER TABLE portal_announcement
            DROP CONSTRAINT IF EXISTS ck_portal_announcement_status
        """
    )
    op.execute(
        """
        ALTER TABLE portal_announcement
            ADD CONSTRAINT ck_portal_announcement_status
            CHECK (status IN ('sent', 'revoked'))
        """
    )
    op.execute(
        """
        ALTER TABLE portal_announcement
            DROP COLUMN IF EXISTS updated_at,
            DROP COLUMN IF EXISTS archived_at,
            DROP COLUMN IF EXISTS feishu_failed_count,
            DROP COLUMN IF EXISTS feishu_unbound_count,
            DROP COLUMN IF EXISTS feishu_sent_count,
            DROP COLUMN IF EXISTS sync_feishu
        """
    )
    op.execute(
        """
        ALTER TABLE portal_announcement_recipient
            DROP COLUMN IF EXISTS feishu_sent_at,
            DROP COLUMN IF EXISTS feishu_message,
            DROP COLUMN IF EXISTS feishu_status
        """
    )
