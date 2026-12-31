"""Reconcile history again with authoritative SDK login identity flags."""

from alembic import op


revision = "20261231_0023"
down_revision = "20261231_0022"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "UPDATE ops.message_center_conversations "
        "SET history_message_id='', last_message_role=''"
    )


def downgrade() -> None:
    pass

