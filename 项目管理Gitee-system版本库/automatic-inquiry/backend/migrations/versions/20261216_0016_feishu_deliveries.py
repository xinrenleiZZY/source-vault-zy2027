"""Persist Feishu report deliveries and retry state."""

from alembic import op


revision = "20261216_0016"
down_revision = "20261207_0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("SELECT pg_advisory_xact_lock(7620261216)")
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS ops.feishu_deliveries (
            id              TEXT PRIMARY KEY,
            campaign_id     BIGINT NOT NULL,
            chat_id         TEXT NOT NULL DEFAULT '',
            app_id          TEXT NOT NULL DEFAULT '',
            send_card       BIGINT NOT NULL DEFAULT 1,
            send_file       BIGINT NOT NULL DEFAULT 1,
            card_sent       BIGINT NOT NULL DEFAULT 0,
            file_sent       BIGINT,
            status          TEXT NOT NULL,
            attempts        BIGINT NOT NULL DEFAULT 0,
            max_attempts    BIGINT NOT NULL DEFAULT 3,
            next_attempt_at BIGINT NOT NULL DEFAULT 0,
            retryable       BIGINT NOT NULL DEFAULT 0,
            provider_code   TEXT NOT NULL DEFAULT '',
            last_error      TEXT NOT NULL DEFAULT '',
            result_json     TEXT NOT NULL DEFAULT '{}',
            requested_by    TEXT NOT NULL DEFAULT '',
            created_at      BIGINT NOT NULL,
            updated_at      BIGINT NOT NULL,
            finished_at     BIGINT
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_feishu_delivery_due "
        "ON ops.feishu_deliveries(status, next_attempt_at)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_feishu_delivery_campaign "
        "ON ops.feishu_deliveries(campaign_id, created_at DESC)"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS ops.feishu_deliveries")
