"""store FBA FC transfer inventory for advance-add available stock

Revision ID: 0027_advance_add_fc_transfers
Revises: 0026_advance_add_history
Create Date: 2026-12-02
"""

import sqlalchemy as sa
from alembic import op


revision = "0027_advance_add_fc_transfers"
down_revision = "0026_advance_add_history"
branch_labels = None
depends_on = None

TABLE_NAME = "old_product_advance_add_results"
COLUMN_NAME = "fba_fc_transfers"


def upgrade() -> None:
    columns = {
        column["name"]
        for column in sa.inspect(op.get_bind()).get_columns(TABLE_NAME)
    }
    if COLUMN_NAME not in columns:
        op.add_column(
            TABLE_NAME,
            sa.Column(COLUMN_NAME, sa.Integer(), nullable=True),
        )


def downgrade() -> None:
    columns = {
        column["name"]
        for column in sa.inspect(op.get_bind()).get_columns(TABLE_NAME)
    }
    if COLUMN_NAME in columns:
        op.drop_column(TABLE_NAME, COLUMN_NAME)
