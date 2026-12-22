"""add multi-festival candidates and runtime cycle fields

Revision ID: 0031_multi_festival_cycle
Revises: 0030_festival_year_views
Create Date: 2026-12-07
"""

import sqlalchemy as sa
from alembic import op


revision = "0031_multi_festival_cycle"
down_revision = "0030_festival_year_views"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    product_columns = {column["name"] for column in inspector.get_columns("products")}
    additions = {
        "analysis_mode": sa.Column("analysis_mode", sa.String(length=16), nullable=True),
        "active_festival": sa.Column("active_festival", sa.String(length=100), nullable=True),
        "cycle_resolution_status": sa.Column("cycle_resolution_status", sa.String(length=32), nullable=True),
        "cycle_resolved_at": sa.Column("cycle_resolved_at", sa.DateTime(), nullable=True),
        "classification_error": sa.Column("classification_error", sa.Text(), nullable=True),
        "cycle_resolution_error": sa.Column("cycle_resolution_error", sa.Text(), nullable=True),
    }
    for name, column in additions.items():
        if name not in product_columns:
            op.add_column("products", column)

    op.alter_column("products", "product_type", existing_type=sa.String(length=20), type_=sa.String(length=32))
    op.alter_column("products", "festival", existing_type=sa.String(length=50), type_=sa.String(length=100))

    op.execute(
        sa.text(
            """
            UPDATE products
            SET
                analysis_mode = CASE
                    WHEN product_type = '长期产品' THEN 'long_term'
                    WHEN product_type = '节日产品' THEN 'festival'
                    ELSE 'invalid'
                END,
                active_festival = CASE
                    WHEN product_type = '节日产品' THEN festival
                    ELSE NULL
                END,
                cycle_resolution_status = CASE
                    WHEN product_type = '长期产品' THEN 'no_active_festival'
                    WHEN product_type = '节日产品' THEN 'normal'
                    ELSE 'calendar_error'
                END,
                cycle_resolved_at = CURRENT_TIMESTAMP
            WHERE analysis_mode IS NULL
            """
        )
    )

    if not inspector.has_table("product_festival_candidates"):
        op.create_table(
            "product_festival_candidates",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column(
                "asin",
                sa.String(length=20),
                sa.ForeignKey("products.asin", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("festival", sa.String(length=100), nullable=False),
            sa.Column("source_tags", sa.JSON(), nullable=False),
            sa.Column("priority", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint(
                "asin",
                "festival",
                name="uq_product_festival_candidate",
            ),
        )
        op.create_index(
            "ix_product_festival_candidates_asin",
            "product_festival_candidates",
            ["asin"],
        )
        op.create_index(
            "ix_product_festival_candidates_festival",
            "product_festival_candidates",
            ["festival"],
        )


def downgrade() -> None:
    op.drop_index("ix_product_festival_candidates_festival", table_name="product_festival_candidates")
    op.drop_index("ix_product_festival_candidates_asin", table_name="product_festival_candidates")
    op.drop_table("product_festival_candidates")
    op.drop_column("products", "cycle_resolution_error")
    op.drop_column("products", "classification_error")
    op.drop_column("products", "cycle_resolved_at")
    op.drop_column("products", "cycle_resolution_status")
    op.drop_column("products", "active_festival")
    op.drop_column("products", "analysis_mode")
    op.alter_column("products", "festival", existing_type=sa.String(length=100), type_=sa.String(length=50))
    op.alter_column("products", "product_type", existing_type=sa.String(length=32), type_=sa.String(length=20))
