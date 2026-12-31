"""Force one bounded history reconciliation after direction classification fix."""

from alembic import op


revision = "20261231_0022"
down_revision = "20261231_0021"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Existing rows used selfState as the primary direction signal. Clear only
    # the fetched watermark so the normal rate-limited worker reloads the
    # latest 50 messages and updates their role with sender identity matching.
    op.execute(
        "UPDATE ops.message_center_conversations "
        "SET history_message_id='', last_message_role=''"
    )


def downgrade() -> None:
    # Data repair is intentionally not reversible. Rebuilt roles remain more
    # accurate than the legacy selfState-only classification.
    pass

