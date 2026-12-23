"""allow multiple calendar rules on one date

Revision ID: d2e9f6b8a413
Revises: c0d4e8f1a732
Create Date: 2026-12-19
"""

from typing import Sequence, Union

from alembic import op


revision: str = "d2e9f6b8a413"
down_revision: Union[str, Sequence[str], None] = "c0d4e8f1a732"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("company_calendar_date") as batch_op:
        batch_op.drop_constraint(
            "uq_company_calendar_date",
            type_="unique",
        )
    op.create_index(
        "ix_calendar_company_date",
        "company_calendar_date",
        ["company_id", "work_date"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_calendar_company_date", table_name="company_calendar_date")
    with op.batch_alter_table("company_calendar_date") as batch_op:
        batch_op.create_unique_constraint(
            "uq_company_calendar_date",
            ["company_id", "work_date"],
        )
