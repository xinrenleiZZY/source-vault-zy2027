"""Add durable job claims for multi-instance API workers.

Revision ID: 20261106_0005
Revises: 20261106_0004
"""

from alembic import op


revision = "20261106_0005"
down_revision = "20261106_0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE ops.jobs ADD COLUMN IF NOT EXISTS account_id TEXT")
    op.execute("ALTER TABLE ops.jobs ADD COLUMN IF NOT EXISTS claimed_by TEXT")
    op.execute("ALTER TABLE ops.jobs ADD COLUMN IF NOT EXISTS claimed_at BIGINT")
    op.execute("ALTER TABLE ops.jobs ADD COLUMN IF NOT EXISTS lease_until BIGINT")
    op.execute(
        "UPDATE ops.jobs SET account_id=COALESCE("
        "NULLIF(payload::jsonb->>'_accountId',''), 'no1') "
        "WHERE account_id IS NULL OR account_id=''"
    )
    op.execute("ALTER TABLE ops.jobs ALTER COLUMN account_id SET NOT NULL")
    op.execute("ALTER TABLE ops.jobs ALTER COLUMN account_id SET DEFAULT 'no1'")
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_jobs_account_status "
        "ON ops.jobs(account_id, status, priority, created_at)"
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_jobs_one_running_account "
        "ON ops.jobs(account_id) WHERE status='running'"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ops.uq_jobs_one_running_account")
    op.execute("DROP INDEX IF EXISTS ops.idx_jobs_account_status")
    op.execute("ALTER TABLE ops.jobs DROP COLUMN IF EXISTS lease_until")
    op.execute("ALTER TABLE ops.jobs DROP COLUMN IF EXISTS claimed_at")
    op.execute("ALTER TABLE ops.jobs DROP COLUMN IF EXISTS claimed_by")
    op.execute("ALTER TABLE ops.jobs DROP COLUMN IF EXISTS account_id")
