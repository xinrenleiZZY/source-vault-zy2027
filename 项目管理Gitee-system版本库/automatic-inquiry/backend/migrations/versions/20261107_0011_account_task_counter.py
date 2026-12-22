"""Make task inquiry sequence continuous per browser account.

Revision ID: 20261107_0011
Revises: 20261107_0010
Create Date: 2026-11-07
"""

from alembic import op


revision = "20261107_0011"
down_revision = "20261107_0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
          CREATE TABLE IF NOT EXISTS ops.campaign_task_counters_account (
              account_id TEXT PRIMARY KEY,
              last_seq   BIGINT NOT NULL
          );
          IF to_regclass('ops.campaign_task_counters') IS NOT NULL THEN
            INSERT INTO ops.campaign_task_counters_account(account_id, last_seq)
            SELECT account_id, MAX(last_seq)
            FROM ops.campaign_task_counters
            GROUP BY account_id
            ON CONFLICT (account_id) DO UPDATE
            SET last_seq = GREATEST(
              ops.campaign_task_counters_account.last_seq,
              excluded.last_seq
            );
            DROP TABLE ops.campaign_task_counters;
          END IF;
          ALTER TABLE ops.campaign_task_counters_account
            RENAME TO campaign_task_counters;
        END $$;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
          CREATE TABLE IF NOT EXISTS ops.campaign_task_counters_by_date (
              account_id TEXT NOT NULL,
              task_date  TEXT NOT NULL,
              last_seq   BIGINT NOT NULL,
              PRIMARY KEY (account_id, task_date)
          );
          IF to_regclass('ops.campaign_task_counters') IS NOT NULL THEN
            INSERT INTO ops.campaign_task_counters_by_date(
                account_id, task_date, last_seq
            )
            SELECT account_id, to_char(now(), 'YYYYMMDD'), last_seq
            FROM ops.campaign_task_counters
            ON CONFLICT (account_id, task_date) DO NOTHING;
            DROP TABLE ops.campaign_task_counters;
          END IF;
          ALTER TABLE ops.campaign_task_counters_by_date
            RENAME TO campaign_task_counters;
        END $$;
        """
    )
