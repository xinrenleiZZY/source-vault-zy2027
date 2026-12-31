"""Add account-scoped message-center read model."""

from alembic import op


revision = "20261231_0021"
down_revision = "20261230_0020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("SELECT pg_advisory_xact_lock(7620261232)")
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS ops.message_center_sync (
            account_id TEXT PRIMARY KEY,
            source TEXT NOT NULL DEFAULT '1688-webim',
            sdk_version TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'unknown',
            login_ok BIGINT NOT NULL DEFAULT 0,
            bound BIGINT NOT NULL DEFAULT 0,
            queue_size BIGINT NOT NULL DEFAULT 0,
            last_poll_at BIGINT,
            last_reconcile_at BIGINT,
            last_event_at BIGINT,
            last_error TEXT NOT NULL DEFAULT '',
            updated_at BIGINT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS ops.message_center_conversations (
            account_id TEXT NOT NULL,
            conv_key TEXT NOT NULL,
            conv_name TEXT NOT NULL DEFAULT '',
            peer_name TEXT NOT NULL DEFAULT '',
            self_name TEXT NOT NULL DEFAULT '',
            source_unread_count BIGINT NOT NULL DEFAULT 0,
            last_message_id TEXT NOT NULL DEFAULT '',
            last_message_preview TEXT NOT NULL DEFAULT '',
            last_message_role TEXT NOT NULL DEFAULT '',
            last_message_at BIGINT NOT NULL DEFAULT 0,
            history_message_id TEXT NOT NULL DEFAULT '',
            history_synced_at BIGINT NOT NULL DEFAULT 0,
            source TEXT NOT NULL DEFAULT '1688-webim',
            raw_json TEXT NOT NULL DEFAULT '{}',
            updated_at BIGINT NOT NULL,
            PRIMARY KEY (account_id, conv_key)
        );
        CREATE INDEX IF NOT EXISTS idx_mc_conversations_account_time
            ON ops.message_center_conversations(account_id, last_message_at DESC);
        CREATE TABLE IF NOT EXISTS ops.message_center_messages (
            account_id TEXT NOT NULL,
            conv_key TEXT NOT NULL,
            message_id TEXT NOT NULL,
            source_message_id TEXT NOT NULL DEFAULT '',
            client_message_id TEXT NOT NULL DEFAULT '',
            source TEXT NOT NULL DEFAULT '1688-webim',
            role TEXT NOT NULL DEFAULT 'supplier',
            sender_id TEXT NOT NULL DEFAULT '',
            sender_name TEXT NOT NULL DEFAULT '',
            receiver_id TEXT NOT NULL DEFAULT '',
            receiver_name TEXT NOT NULL DEFAULT '',
            sent_at BIGINT NOT NULL DEFAULT 0,
            message_type TEXT NOT NULL DEFAULT 'text',
            text_content TEXT NOT NULL DEFAULT '',
            image_url TEXT NOT NULL DEFAULT '',
            raw_type TEXT NOT NULL DEFAULT '',
            raw_json TEXT NOT NULL DEFAULT '{}',
            send_status TEXT NOT NULL DEFAULT 'received',
            created_at BIGINT NOT NULL,
            updated_at BIGINT NOT NULL,
            PRIMARY KEY (account_id, message_id)
        );
        CREATE INDEX IF NOT EXISTS idx_mc_messages_thread
            ON ops.message_center_messages(account_id, conv_key, sent_at DESC);
        CREATE INDEX IF NOT EXISTS idx_mc_messages_source
            ON ops.message_center_messages(account_id, conv_key, source_message_id);
        CREATE TABLE IF NOT EXISTS ops.message_center_state (
            account_id TEXT NOT NULL,
            conv_key TEXT NOT NULL,
            local_read_at BIGINT NOT NULL DEFAULT 0,
            last_read_message_id TEXT NOT NULL DEFAULT '',
            manual_takeover BIGINT NOT NULL DEFAULT 0,
            manual_takeover_by TEXT NOT NULL DEFAULT '',
            manual_takeover_at BIGINT,
            updated_at BIGINT NOT NULL,
            PRIMARY KEY (account_id, conv_key)
        );
        CREATE TABLE IF NOT EXISTS ops.message_center_outbox (
            id TEXT PRIMARY KEY,
            kind TEXT NOT NULL,
            campaign_id BIGINT NOT NULL DEFAULT 0,
            account_id TEXT NOT NULL,
            conv_key TEXT NOT NULL,
            message_id TEXT NOT NULL DEFAULT '',
            payload_json TEXT NOT NULL DEFAULT '{}',
            status TEXT NOT NULL DEFAULT 'pending',
            attempts BIGINT NOT NULL DEFAULT 0,
            next_attempt_at BIGINT NOT NULL DEFAULT 0,
            last_error TEXT NOT NULL DEFAULT '',
            created_at BIGINT NOT NULL,
            processed_at BIGINT
        );
        CREATE INDEX IF NOT EXISTS idx_mc_outbox_due
            ON ops.message_center_outbox(status, next_attempt_at);
        CREATE INDEX IF NOT EXISTS idx_mc_outbox_message
            ON ops.message_center_outbox(account_id, message_id);
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS ops.message_center_outbox")
    op.execute("DROP TABLE IF EXISTS ops.message_center_state")
    op.execute("DROP TABLE IF EXISTS ops.message_center_messages")
    op.execute("DROP TABLE IF EXISTS ops.message_center_conversations")
    op.execute("DROP TABLE IF EXISTS ops.message_center_sync")

