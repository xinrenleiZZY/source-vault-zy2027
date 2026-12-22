"""Add indexes used by paginated list and customer/quote read models."""

from alembic import op


revision = "20261207_0015"
down_revision = "20261116_0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 两个 API 副本会同时执行 Alembic。PostgreSQL 的
    # CREATE INDEX IF NOT EXISTS 在并发 DDL 下仍可能同时通过存在性检查，
    # 后提交者会拿到 pg_class 唯一键冲突；迁移期统一用项目现有的 advisory
    # lock 串行化，保证滚动发布可重复执行。
    op.execute("SELECT pg_advisory_xact_lock(7620261130)")
    statements = (
        "CREATE INDEX IF NOT EXISTS idx_jobs_status_created "
        "ON ops.jobs(status, created_at DESC)",
        "CREATE INDEX IF NOT EXISTS idx_messages_account_conv_time "
        "ON business.messages("
        "account_id, conv_key, COALESCE(msg_epoch, captured_at) DESC)",
        "CREATE INDEX IF NOT EXISTS idx_quotes_account_conv_campaign "
        "ON business.supplier_quotes("
        "account_id, conv_key, campaign_id, updated_at DESC)",
        "CREATE INDEX IF NOT EXISTS idx_contacts_account_campaign_conv "
        "ON business.task_contacts(account_id, campaign_id, conv_key)",
        "CREATE INDEX IF NOT EXISTS idx_phrase_sends_account_campaign_conv "
        "ON business.phrase_sends(account_id, campaign_id, conv_key)",
        "CREATE INDEX IF NOT EXISTS idx_offer_prices_account_offer "
        "ON business.offer_prices(account_id, offer_id, id DESC)",
    )
    for statement in statements:
        op.execute(statement)


def downgrade() -> None:
    for index_name in (
        "idx_jobs_status_created",
        "idx_messages_account_conv_time",
        "idx_quotes_account_conv_campaign",
        "idx_contacts_account_campaign_conv",
        "idx_phrase_sends_account_campaign_conv",
        "idx_offer_prices_account_offer",
    ):
        schema = "ops" if index_name == "idx_jobs_status_created" else "business"
        op.execute(f"DROP INDEX IF EXISTS {schema}.{index_name}")
