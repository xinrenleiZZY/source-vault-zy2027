"""Persist Feishu robots, groups, routing, and campaign bindings."""

from alembic import op


revision = "20261107_0008"
down_revision = "20261107_0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")
    op.execute("""
        CREATE TABLE IF NOT EXISTS ops.feishu_apps (
            app_id TEXT PRIMARY KEY, name TEXT NOT NULL, secret_enc BYTEA NOT NULL,
            enabled BIGINT NOT NULL DEFAULT 1,
            created_at BIGINT NOT NULL, updated_at BIGINT NOT NULL
        )""")
    op.execute("""
        CREATE TABLE IF NOT EXISTS ops.feishu_groups (
            chat_id TEXT PRIMARY KEY, name TEXT NOT NULL, description TEXT DEFAULT '',
            enabled BIGINT NOT NULL DEFAULT 1,
            created_at BIGINT NOT NULL, updated_at BIGINT NOT NULL
        )""")
    op.execute("""
        CREATE TABLE IF NOT EXISTS ops.feishu_config (
            id BIGINT PRIMARY KEY DEFAULT 1,
            default_chat_id TEXT DEFAULT '', alert_chat_ids TEXT DEFAULT '[]',
            group_whitelist TEXT DEFAULT '[]',
            receive_id_type TEXT NOT NULL DEFAULT 'chat_id',
            updated_at BIGINT NOT NULL
        )""")
    op.execute("""
        CREATE TABLE IF NOT EXISTS ops.campaign_feishu_settings (
            campaign_id BIGINT PRIMARY KEY,
            feishu_app_id TEXT NOT NULL, feishu_chat_id TEXT NOT NULL,
            updated_at BIGINT NOT NULL
        )""")
    op.execute(
        "ALTER TABLE ops.pricing_templates "
        "ADD COLUMN IF NOT EXISTS feishu_app_id TEXT DEFAULT ''"
    )
    op.execute(
        "ALTER TABLE ops.pricing_templates "
        "ADD COLUMN IF NOT EXISTS feishu_chat_id TEXT DEFAULT ''"
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE ops.pricing_templates DROP COLUMN IF EXISTS feishu_chat_id"
    )
    op.execute(
        "ALTER TABLE ops.pricing_templates DROP COLUMN IF EXISTS feishu_app_id"
    )
    op.execute("DROP TABLE IF EXISTS ops.campaign_feishu_settings")
    op.execute("DROP TABLE IF EXISTS ops.feishu_config")
    op.execute("DROP TABLE IF EXISTS ops.feishu_groups")
    op.execute("DROP TABLE IF EXISTS ops.feishu_apps")
