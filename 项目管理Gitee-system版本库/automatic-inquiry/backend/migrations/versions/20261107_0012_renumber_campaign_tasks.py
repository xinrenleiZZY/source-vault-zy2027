"""Renumber historical tasks continuously per browser account.

Revision ID: 20261107_0012
Revises: 20261107_0011
Create Date: 2026-11-07
"""

from alembic import op


revision = "20261107_0012"
down_revision = "20261107_0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TEMP TABLE campaign_task_renumber AS
        SELECT
          m.campaign_id,
          UPPER(COALESCE(a.account_id, 'no1')) AS account_id,
          CASE
            WHEN split_part(m.task_no, '_', 3) ~ '^[0-9]{8}$'
              THEN split_part(m.task_no, '_', 3)
            ELSE to_char(
              to_timestamp(COALESCE(m.created_at, 0) / 1000.0),
              'YYYYMMDD'
            )
          END AS date_key,
          ROW_NUMBER() OVER (
            PARTITION BY UPPER(COALESCE(a.account_id, 'no1'))
            ORDER BY COALESCE(m.created_at, 0), m.campaign_id
          ) AS seq
        FROM ops.campaign_metadata m
        LEFT JOIN ops.campaign_accounts a ON a.campaign_id = m.campaign_id;

        UPDATE ops.campaign_metadata m
        SET task_no = '__renumber__' || m.campaign_id::text;

        UPDATE ops.campaign_metadata m
        SET task_no =
          'A112_' || r.account_id || '_' || r.date_key ||
          '_inquiry' || lpad(r.seq::text, 3, '0')
        FROM campaign_task_renumber r
        WHERE r.campaign_id = m.campaign_id;

        INSERT INTO ops.campaign_task_counters(account_id, last_seq)
        SELECT account_id, MAX(seq)
        FROM campaign_task_renumber
        GROUP BY account_id
        ON CONFLICT (account_id) DO UPDATE
        SET last_seq = GREATEST(
          ops.campaign_task_counters.last_seq,
          excluded.last_seq
        );

        DROP TABLE campaign_task_renumber;
        """
    )


def downgrade() -> None:
    # 历史编号的前后对应关系不保留，避免降级时再次制造重复序号。
    pass
