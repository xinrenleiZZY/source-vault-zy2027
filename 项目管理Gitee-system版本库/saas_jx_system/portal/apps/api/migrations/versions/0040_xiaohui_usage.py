"""Add Xiao Hui request usage analytics."""
from __future__ import annotations

from alembic import op

revision = "0040"
down_revision = "0039"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS xiaohui_usage_event (
            id                     bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            tenant_id              bigint NOT NULL,
            source                 varchar(24) NOT NULL DEFAULT 'api',
            actor_type             varchar(24) NOT NULL,
            actor_id               varchar(128) NOT NULL,
            actor_name             varchar(200) NULL,
            actor_username         varchar(100) NULL,
            principal_user_id      integer NULL,
            chat_id                varchar(128) NULL,
            bot_name               varchar(120) NULL,
            bot_app_id             varchar(100) NULL,
            message_id             varchar(128) NULL,
            query_hash             varchar(64) NOT NULL,
            answer_mode            varchar(64) NULL,
            tool_names             jsonb NOT NULL DEFAULT '[]'::jsonb,
            replenishment_used     boolean NOT NULL DEFAULT false,
            replenishment_asins    jsonb NOT NULL DEFAULT '[]'::jsonb,
            image_count            smallint NOT NULL DEFAULT 0,
            status                 varchar(20) NOT NULL DEFAULT 'success',
            duration_ms            integer NULL,
            created_at             timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT ck_xiaohui_usage_source
                CHECK (source IN ('web', 'feishu', 'api')),
            CONSTRAINT ck_xiaohui_usage_status
                CHECK (status IN ('success', 'failed', 'cancelled'))
        )
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_xiaohui_usage_tenant_created
            ON xiaohui_usage_event (tenant_id, created_at DESC)
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_xiaohui_usage_tenant_actor
            ON xiaohui_usage_event (tenant_id, actor_id, created_at DESC)
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_xiaohui_usage_tenant_source_created
            ON xiaohui_usage_event (tenant_id, source, created_at DESC)
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_xiaohui_usage_replenishment
            ON xiaohui_usage_event (tenant_id, created_at DESC)
            WHERE replenishment_used = true
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS xiaohui_usage_event")
