"""worktime result sheet snapshots

Revision ID: b9e2f7a4c631
Revises: a8d1e6b4c2f0
Create Date: 2026-12-18
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "b9e2f7a4c631"
down_revision: Union[str, Sequence[str], None] = "a8d1e6b4c2f0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "worktime_result_sheet",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("run_id", sa.String(36), nullable=False),
        sa.Column("sheet_key", sa.String(40), nullable=False),
        sa.Column("schema_version", sa.String(32), nullable=False),
        sa.Column("columns", sa.JSON(), nullable=False),
        sa.Column("rows", sa.JSON(), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=False),
        sa.Column("checksum", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["run_id"], ["worktime_calculation_run.run_id"]),
        sa.UniqueConstraint("run_id", "sheet_key", name="uq_worktime_sheet_run_key"),
    )
    op.create_index("ix_worktime_result_sheet_run_id", "worktime_result_sheet", ["run_id"])
    op.create_index("ix_worktime_result_sheet_sheet_key", "worktime_result_sheet", ["sheet_key"])
    op.create_index("ix_worktime_result_sheet_checksum", "worktime_result_sheet", ["checksum"])


def downgrade() -> None:
    op.drop_table("worktime_result_sheet")
