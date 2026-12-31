"""Store AIS-generated human-readable titles for DSH sessions."""

from alembic import op


revision = "20261230_0020"
down_revision = "20261230_0019"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("SELECT pg_advisory_xact_lock(7620261231)")
    op.execute(
        "ALTER TABLE ops.dsh_sessions "
        "ADD COLUMN IF NOT EXISTS title TEXT NOT NULL DEFAULT ''"
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE ops.dsh_sessions "
        "DROP COLUMN IF EXISTS title"
    )
