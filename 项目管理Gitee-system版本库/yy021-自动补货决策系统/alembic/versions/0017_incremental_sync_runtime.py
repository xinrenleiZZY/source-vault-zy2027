"""independent sync schedules and incremental refresh events

Revision ID: 0017_incremental_sync_runtime
Revises: 0016_account_notifications
Create Date: 2026-11-03
"""

from alembic import op

revision = "0017_incremental_sync_runtime"
down_revision = "0016_account_notifications"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE products ADD COLUMN IF NOT EXISTS "
        "purchase_orders_pending_qty INTEGER"
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS sync_schedules (
            sync_key VARCHAR(40) PRIMARY KEY,
            interval_minutes INTEGER NOT NULL DEFAULT 10,
            enabled BOOLEAN NOT NULL DEFAULT TRUE,
            timeout_seconds INTEGER NOT NULL DEFAULT 900,
            next_run_at TIMESTAMP,
            running_until TIMESTAMP,
            last_started_at TIMESTAMP,
            last_success_at TIMESTAMP,
            last_status VARCHAR(20),
            last_error TEXT,
            consecutive_failures INTEGER NOT NULL DEFAULT 0,
            updated_at TIMESTAMP NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_sync_schedules_enabled ON sync_schedules (enabled)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_sync_schedules_next_run_at ON sync_schedules (next_run_at)")
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS data_change_events (
            id BIGSERIAL PRIMARY KEY,
            sync_key VARCHAR(40) NOT NULL,
            changed_asins_json TEXT NOT NULL DEFAULT '[]',
            changed_count INTEGER NOT NULL DEFAULT 0,
            occurred_at TIMESTAMP NOT NULL DEFAULT now(),
            processed_at TIMESTAMP,
            refresh_revision BIGINT
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_data_change_events_sync_key ON data_change_events (sync_key)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_data_change_events_occurred_at ON data_change_events (occurred_at)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_data_change_events_processed_at ON data_change_events (processed_at)")
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS data_refresh_state (
            id INTEGER PRIMARY KEY,
            revision BIGINT NOT NULL DEFAULT 0,
            last_event_id BIGINT NOT NULL DEFAULT 0,
            last_refresh_at TIMESTAMP,
            last_status VARCHAR(20),
            last_error TEXT,
            running_until TIMESTAMP,
            updated_at TIMESTAMP NOT NULL DEFAULT now()
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS data_refresh_state")
    op.execute("DROP TABLE IF EXISTS data_change_events")
    op.execute("DROP TABLE IF EXISTS sync_schedules")
    op.execute("ALTER TABLE products DROP COLUMN IF EXISTS purchase_orders_pending_qty")
