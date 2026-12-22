"""add independent old-product advance-add results

Revision ID: 0025_advance_add
Revises: 0024_user_permission_overrides
Create Date: 2026-11-26
"""

import sqlalchemy as sa
from alembic import op

revision = "0025_advance_add"
down_revision = "0024_user_permission_overrides"
branch_labels = None
depends_on = None

TABLE_NAME = "old_product_advance_add_results"
EXPECTED_COLUMNS = {
    "id",
    "asin",
    "product_name",
    "product_stage",
    "festival_name",
    "calc_date",
    "analysis_year",
    "listing_date",
    "days_until_listing",
    "history_months",
    "history_month_keys",
    "last_year_sales",
    "last_year_sales_amount",
    "last_year_gross_profit",
    "last_year_profit_rate",
    "last_year_ad_spend",
    "last_year_ad_sales",
    "last_year_acos",
    "listing_rating",
    "fba_available",
    "fba_reserved",
    "local_stock",
    "fba_inbound",
    "purchase_on_order",
    "current_inventory",
    "in_transit_total",
    "box_quantity",
    "base_add_qty",
    "first_add_qty",
    "final_add_qty",
    "decision_key",
    "decision_title",
    "visible",
    "data_issues",
    "source_details",
    "ai_status",
    "ai_analysis",
    "ai_risks",
    "ai_confidence",
    "ai_model",
    "ai_evaluation_id",
    "ai_generated_at",
    "created_at",
    "updated_at",
}


def upgrade() -> None:
    bind = op.get_bind()
    tables = set(sa.inspect(bind).get_table_names())
    if TABLE_NAME not in tables:
        op.create_table(
            TABLE_NAME,
            sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column("asin", sa.String(length=20), nullable=False),
            sa.Column("product_name", sa.Text(), nullable=True),
            sa.Column("product_stage", sa.String(length=10), nullable=True),
            sa.Column("festival_name", sa.String(length=100), nullable=True),
            sa.Column("calc_date", sa.Date(), nullable=False),
            sa.Column("analysis_year", sa.Integer(), nullable=False),
            sa.Column("listing_date", sa.Date(), nullable=False),
            sa.Column("days_until_listing", sa.Integer(), nullable=False),
            sa.Column("history_months", sa.Integer(), nullable=True),
            sa.Column("history_month_keys", sa.Text(), nullable=True),
            sa.Column("last_year_sales", sa.Integer(), nullable=True),
            sa.Column("last_year_sales_amount", sa.Float(), nullable=True),
            sa.Column("last_year_gross_profit", sa.Float(), nullable=True),
            sa.Column("last_year_profit_rate", sa.Float(), nullable=True),
            sa.Column("last_year_ad_spend", sa.Float(), nullable=True),
            sa.Column("last_year_ad_sales", sa.Float(), nullable=True),
            sa.Column("last_year_acos", sa.Float(), nullable=True),
            sa.Column("listing_rating", sa.Float(), nullable=True),
            sa.Column("fba_available", sa.Integer(), nullable=True),
            sa.Column("fba_reserved", sa.Integer(), nullable=True),
            sa.Column("local_stock", sa.Integer(), nullable=True),
            sa.Column("fba_inbound", sa.Integer(), nullable=True),
            sa.Column("purchase_on_order", sa.Integer(), nullable=True),
            sa.Column("current_inventory", sa.Integer(), nullable=True),
            sa.Column("in_transit_total", sa.Integer(), nullable=True),
            sa.Column("box_quantity", sa.Integer(), nullable=True),
            sa.Column("base_add_qty", sa.Integer(), nullable=True),
            sa.Column("first_add_qty", sa.Integer(), nullable=True),
            sa.Column("final_add_qty", sa.Integer(), nullable=True),
            sa.Column("decision_key", sa.String(length=30), nullable=False),
            sa.Column("decision_title", sa.String(length=120), nullable=True),
            sa.Column("visible", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("data_issues", sa.Text(), nullable=True),
            sa.Column("source_details", sa.Text(), nullable=True),
            sa.Column("ai_status", sa.String(length=20), nullable=False, server_default="none"),
            sa.Column("ai_analysis", sa.Text(), nullable=True),
            sa.Column("ai_risks", sa.Text(), nullable=True),
            sa.Column("ai_confidence", sa.String(length=10), nullable=True),
            sa.Column("ai_model", sa.String(length=50), nullable=True),
            sa.Column("ai_evaluation_id", sa.BigInteger(), nullable=True),
            sa.Column("ai_generated_at", sa.DateTime(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["asin"], ["products.asin"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(
                ["ai_evaluation_id"], ["ai_evaluations.id"], ondelete="SET NULL"
            ),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint(
                "asin", "listing_date", name="uq_advance_add_asin_listing_date"
            ),
        )
    else:
        existing = {
            column["name"] for column in sa.inspect(bind).get_columns(TABLE_NAME)
        }
        missing = sorted(EXPECTED_COLUMNS - existing)
        if missing:
            raise RuntimeError(f"{TABLE_NAME} 已存在但缺少字段: {', '.join(missing)}")

    for index_name, column_name in (
        ("ix_old_product_advance_add_results_asin", "asin"),
        ("ix_old_product_advance_add_results_calc_date", "calc_date"),
        ("ix_old_product_advance_add_results_listing_date", "listing_date"),
        ("ix_old_product_advance_add_results_decision_key", "decision_key"),
        ("ix_old_product_advance_add_results_visible", "visible"),
        ("ix_old_product_advance_add_results_ai_evaluation_id", "ai_evaluation_id"),
    ):
        op.execute(
            f'CREATE INDEX IF NOT EXISTS "{index_name}" '
            f'ON "{TABLE_NAME}" ("{column_name}")'
        )


def downgrade() -> None:
    op.execute(f'DROP TABLE IF EXISTS "{TABLE_NAME}" CASCADE')
