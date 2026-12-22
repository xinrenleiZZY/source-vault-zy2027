"""add three-year festival calendar identity and manual protection

Revision ID: 0030_festival_year_views
Revises: 0029_advance_add_exclusions
Create Date: 2026-12-04
"""

import sqlalchemy as sa
from alembic import op


revision = "0030_festival_year_views"
down_revision = "0029_advance_add_exclusions"
branch_labels = None
depends_on = None

TABLE = "festival_calendar"


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    columns = {column["name"] for column in inspector.get_columns(TABLE)}

    if "series_key" not in columns:
        op.add_column(TABLE, sa.Column("series_key", sa.String(length=64), nullable=True))
    if "festival_year" not in columns:
        op.add_column(TABLE, sa.Column("festival_year", sa.Integer(), nullable=True))
    if "is_manual" not in columns:
        op.add_column(
            TABLE,
            sa.Column(
                "is_manual",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            ),
        )

    op.execute(
        sa.text(
            """
            UPDATE festival_calendar
            SET
                series_key = COALESCE(series_key, 'legacy-' || id::text),
                festival_year = COALESCE(
                    festival_year,
                    (
                        SELECT value::integer
                        FROM (
                            SELECT param_value AS value
                            FROM config_params
                            WHERE param_key = 'festival_year_base'
                              AND param_value ~ '^[0-9]+$'
                            LIMIT 1
                        ) configured
                    ),
                    EXTRACT(YEAR FROM CURRENT_DATE)::integer
                )
            """
        )
    )

    op.alter_column(TABLE, "series_key", existing_type=sa.String(length=64), nullable=False)
    op.alter_column(TABLE, "festival_year", existing_type=sa.Integer(), nullable=False)

    indexes = {index["name"] for index in sa.inspect(op.get_bind()).get_indexes(TABLE)}
    if "ix_festival_calendar_series_key" not in indexes:
        op.create_index("ix_festival_calendar_series_key", TABLE, ["series_key"])
    if "ix_festival_calendar_festival_year" not in indexes:
        op.create_index("ix_festival_calendar_festival_year", TABLE, ["festival_year"])

    constraints = {
        constraint["name"]
        for constraint in sa.inspect(op.get_bind()).get_unique_constraints(TABLE)
    }
    if "uq_festival_series_year" not in constraints:
        op.create_unique_constraint(
            "uq_festival_series_year",
            TABLE,
            ["series_key", "festival_year"],
        )


def downgrade() -> None:
    op.drop_constraint("uq_festival_series_year", TABLE, type_="unique")
    op.drop_index("ix_festival_calendar_festival_year", table_name=TABLE)
    op.drop_index("ix_festival_calendar_series_key", table_name=TABLE)
    op.drop_column(TABLE, "is_manual")
    op.drop_column(TABLE, "festival_year")
    op.drop_column(TABLE, "series_key")
