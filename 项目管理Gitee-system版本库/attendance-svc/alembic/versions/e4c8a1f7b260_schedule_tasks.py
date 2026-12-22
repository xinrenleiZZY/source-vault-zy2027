"""schedule task orchestration

Revision ID: e4c8a1f7b260
Revises: d1f7a4c8b920
Create Date: 2026-12-09
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e4c8a1f7b260"
down_revision: Union[str, Sequence[str], None] = "d1f7a4c8b920"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "schedule_task",
        sa.Column("task_id", sa.String(length=64), nullable=False),
        sa.Column("company_ids", sa.JSON(), nullable=False),
        sa.Column("month_from", sa.String(length=7), nullable=False),
        sa.Column("month_to", sa.String(length=7), nullable=False),
        sa.Column("scope_type", sa.String(length=32), nullable=False),
        sa.Column("attendance_group_ids", sa.JSON(), nullable=False),
        sa.Column("employee_ids", sa.JSON(), nullable=False),
        sa.Column("generation_mode", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("total_companies", sa.Integer(), nullable=False),
        sa.Column("total_months", sa.Integer(), nullable=False),
        sa.Column("total_items", sa.Integer(), nullable=False),
        sa.Column("completed_items", sa.Integer(), nullable=False),
        sa.Column("skipped_items", sa.Integer(), nullable=False),
        sa.Column("failed_items", sa.Integer(), nullable=False),
        sa.Column("total_employees", sa.Integer(), nullable=False),
        sa.Column("total_schedules", sa.Integer(), nullable=False),
        sa.Column("total_anomalies", sa.Integer(), nullable=False),
        sa.Column(
            "cancel_requested",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column("created_by", sa.String(length=120), nullable=False),
        sa.Column("created_by_name", sa.String(length=200), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.PrimaryKeyConstraint("task_id"),
    )
    op.create_index(
        "ix_schedule_task_status",
        "schedule_task",
        ["status"],
    )
    op.create_index(
        "ix_schedule_task_created_at",
        "schedule_task",
        ["created_at"],
    )
    op.create_table(
        "schedule_task_item",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("task_id", sa.String(length=64), nullable=False),
        sa.Column("company_id", sa.String(length=64), nullable=False),
        sa.Column("month", sa.String(length=7), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("employee_count", sa.Integer(), nullable=False),
        sa.Column("schedule_count", sa.Integer(), nullable=False),
        sa.Column("anomaly_count", sa.Integer(), nullable=False),
        sa.Column("run_id", sa.String(length=64)),
        sa.Column("error_message", sa.Text()),
        sa.Column("skipped_reason", sa.String(length=500)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["schedule_task.task_id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "task_id",
            "company_id",
            "month",
            name="uq_schedule_task_item_company_month",
        ),
    )
    op.create_index(
        "ix_schedule_task_item_task_id",
        "schedule_task_item",
        ["task_id"],
    )
    op.create_index(
        "ix_schedule_task_item_company_id",
        "schedule_task_item",
        ["company_id"],
    )
    op.create_index(
        "ix_schedule_task_item_month",
        "schedule_task_item",
        ["month"],
    )
    op.create_index(
        "ix_schedule_task_item_status",
        "schedule_task_item",
        ["status"],
    )


def downgrade() -> None:
    op.drop_table("schedule_task_item")
    op.drop_table("schedule_task")
