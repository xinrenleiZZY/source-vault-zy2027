"""Remove callback-derived duplicates and reconcile canonical message identity."""

from alembic import op


revision = "20261231_0024"
down_revision = "20261231_0023"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Older listeners only had partial callback shapes. When messageId/time
    # were unavailable they generated a time-dependent derived primary key,
    # producing one extra row for every send. History/backfill now supplies the
    # real WebIM messageId, so these rows are safe to remove and rebuild.
    op.execute(
        "DELETE FROM ops.message_center_messages "
        "WHERE source='1688-webim' AND source_message_id LIKE 'derived-%'"
    )
    op.execute(
        "UPDATE ops.message_center_conversations "
        "SET history_message_id='', last_message_role=''"
    )


def downgrade() -> None:
    pass

