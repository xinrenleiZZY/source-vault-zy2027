"""产品成本表多来源毛重字段

Revision ID: 0022_product_weight_sources
Revises: 0021_notification_clear_read
Create Date: 2026-11-16
"""

from alembic import op

revision = "0022_product_weight_sources"
down_revision = "0021_notification_clear_read"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE products "
        "ADD COLUMN IF NOT EXISTS lingxing_gross_weight_kg DOUBLE PRECISION"
    )
    op.execute(
        "ALTER TABLE products "
        "ADD COLUMN IF NOT EXISTS cost_table_weight_kg DOUBLE PRECISION"
    )
    op.execute(
        "ALTER TABLE products "
        "ADD COLUMN IF NOT EXISTS lingxing_box_weight_kg DOUBLE PRECISION"
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE products DROP COLUMN IF EXISTS lingxing_box_weight_kg"
    )
    op.execute(
        "ALTER TABLE products DROP COLUMN IF EXISTS cost_table_weight_kg"
    )
    op.execute(
        "ALTER TABLE products DROP COLUMN IF EXISTS lingxing_gross_weight_kg"
    )
