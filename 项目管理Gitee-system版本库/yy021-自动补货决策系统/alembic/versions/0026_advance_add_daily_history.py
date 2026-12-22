"""keep old-product advance-add history by analysis date

Revision ID: 0026_advance_add_history
Revises: 0025_advance_add
Create Date: 2026-12-02
"""

from alembic import op


revision = "0026_advance_add_history"
down_revision = "0025_advance_add"
branch_labels = None
depends_on = None

TABLE_NAME = "old_product_advance_add_results"
OLD_CONSTRAINT = "uq_advance_add_asin_listing_date"
NEW_CONSTRAINT = "uq_advance_add_asin_listing_calc_date"


def upgrade() -> None:
    op.drop_constraint(OLD_CONSTRAINT, TABLE_NAME, type_="unique")
    op.create_unique_constraint(
        NEW_CONSTRAINT,
        TABLE_NAME,
        ["asin", "listing_date", "calc_date"],
    )


def downgrade() -> None:
    op.drop_constraint(NEW_CONSTRAINT, TABLE_NAME, type_="unique")
    op.create_unique_constraint(
        OLD_CONSTRAINT,
        TABLE_NAME,
        ["asin", "listing_date"],
    )
