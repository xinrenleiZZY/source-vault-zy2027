"""worktime scheduler runs

Revision ID: f5a7c1d9e204
Revises: e4f8a2c7b915
Create Date: 2026-12-19
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "f5a7c1d9e204"
down_revision: Union[str, Sequence[str], None] = "e4f8a2c7b915"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "worktime_scheduler_run",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("task_type", sa.String(40), nullable=False),
        sa.Column("schedule_key", sa.String(80), nullable=False),
        sa.Column("scheduled_for", sa.DateTime(timezone=True), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("company_count", sa.Integer(), nullable=False),
        sa.Column("previous_people", sa.Integer(), nullable=False),
        sa.Column("current_people", sa.Integer(), nullable=False),
        sa.Column("added_people", sa.Integer(), nullable=False),
        sa.Column("removed_people", sa.Integer(), nullable=False),
        sa.Column("changed_people", sa.Integer(), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.String(128), nullable=False),
    )
    for column in ("task_type", "schedule_key", "period_start", "period_end", "status"):
        op.create_index(
            f"ix_worktime_scheduler_run_{column}",
            "worktime_scheduler_run",
            [column],
            unique=column == "schedule_key",
        )


def downgrade() -> None:
    op.drop_table("worktime_scheduler_run")
