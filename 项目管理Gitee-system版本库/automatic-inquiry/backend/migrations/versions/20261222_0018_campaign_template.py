"""Persist the pricing template selected when a campaign is created."""

from alembic import op


revision = "20261222_0018"
down_revision = "20261218_0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("SELECT pg_advisory_xact_lock(7620261222)")
    op.execute(
        "ALTER TABLE ops.campaign_metadata "
        "ADD COLUMN IF NOT EXISTS template_id BIGINT"
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE ops.campaign_metadata DROP COLUMN IF EXISTS template_id"
    )
