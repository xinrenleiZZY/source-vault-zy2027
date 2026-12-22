"""Add campaign task numbers and portal operator metadata.

Revision ID: 20261107_0007
Revises: 20261106_0006
Create Date: 2026-11-07
"""

from alembic import op


revision = "20261107_0007"
down_revision = "20261106_0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS ops.campaign_task_counters (
            account_id  TEXT NOT NULL,
            task_date   TEXT NOT NULL,
            last_seq    BIGINT NOT NULL,
            PRIMARY KEY (account_id, task_date)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS ops.campaign_metadata (
            campaign_id       BIGINT PRIMARY KEY,
            task_no           TEXT NOT NULL UNIQUE,
            created_by        TEXT DEFAULT '',
            created_by_name   TEXT DEFAULT '',
            launched_by       TEXT DEFAULT '',
            launched_by_name  TEXT DEFAULT '',
            created_at        BIGINT,
            launched_at       BIGINT
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_campaign_metadata_created_by "
        "ON ops.campaign_metadata(created_by)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_campaign_metadata_launched_by "
        "ON ops.campaign_metadata(launched_by)"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS ops.campaign_metadata")
    op.execute("DROP TABLE IF EXISTS ops.campaign_task_counters")
