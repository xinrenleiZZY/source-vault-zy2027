"""Remove duplicate manual rows after authoritative callback/history mapping."""

from alembic import op


revision = "20261231_0025"
down_revision = "20261231_0024"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        DELETE FROM ops.message_center_messages m
        WHERE m.source='ais-manual'
          AND m.source_message_id=''
          AND EXISTS (
              SELECT 1
              FROM ops.message_center_messages r
              WHERE r.account_id=m.account_id
                AND r.conv_key=m.conv_key
                AND r.source='1688-webim'
                AND r.text_content=m.text_content
                AND r.sent_at BETWEEN m.sent_at-600000 AND m.sent_at+600000
          )
        """
    )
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

