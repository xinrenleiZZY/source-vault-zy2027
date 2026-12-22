"""persist account-level Lingxing 429 cooldowns

Revision ID: 0019_station_risk_cooldown
Revises: 0018_sync_automation_control
Create Date: 2026-11-04
"""

from alembic import op

revision = "0019_station_risk_cooldown"
down_revision = "0018_sync_automation_control"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS station_risk_cooldowns (
            profile_key VARCHAR(16) PRIMARY KEY,
            status VARCHAR(16) NOT NULL DEFAULT 'ready',
            triggered_at TIMESTAMP,
            cooldown_until TIMESTAMP,
            retry_after_seconds INTEGER,
            http_status INTEGER,
            route VARCHAR(40),
            endpoint TEXT,
            message TEXT,
            trigger_count INTEGER NOT NULL DEFAULT 0,
            updated_at TIMESTAMP NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_station_risk_cooldowns_status "
        "ON station_risk_cooldowns (status)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_station_risk_cooldowns_until "
        "ON station_risk_cooldowns (cooldown_until)"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS station_risk_cooldowns")
