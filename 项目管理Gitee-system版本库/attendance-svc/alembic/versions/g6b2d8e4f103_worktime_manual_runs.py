"""worktime manual run type and operator

Revision ID: g6b2d8e4f103
Revises: f5a7c1d9e204
Create Date: 2026-12-19
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "g6b2d8e4f103"
down_revision: Union[str, Sequence[str], None] = "f5a7c1d9e204"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "worktime_scheduler_run",
        sa.Column("trigger_type", sa.String(24), nullable=False, server_default="SCHEDULED"),
    )
    op.add_column(
        "worktime_scheduler_run",
        sa.Column("company_id", sa.String(64), nullable=True),
    )
    op.add_column(
        "worktime_scheduler_run",
        sa.Column("operator_uid", sa.String(128), nullable=True),
    )
    op.add_column(
        "worktime_scheduler_run",
        sa.Column("operator_name", sa.String(200), nullable=True),
    )
    op.create_index("ix_worktime_scheduler_run_trigger_type", "worktime_scheduler_run", ["trigger_type"])
    op.create_index("ix_worktime_scheduler_run_company_id", "worktime_scheduler_run", ["company_id"])
    op.create_index(
        "uq_worktime_manual_running",
        "worktime_scheduler_run",
        ["company_id", "period_start", "period_end"],
        unique=True,
        postgresql_where=sa.text("status = 'RUNNING' AND trigger_type = 'MANUAL'"),
        sqlite_where=sa.text("status = 'RUNNING' AND trigger_type = 'MANUAL'"),
    )


def downgrade() -> None:
    op.drop_index("uq_worktime_manual_running", table_name="worktime_scheduler_run")
    op.drop_index("ix_worktime_scheduler_run_company_id", table_name="worktime_scheduler_run")
    op.drop_index("ix_worktime_scheduler_run_trigger_type", table_name="worktime_scheduler_run")
    op.drop_column("worktime_scheduler_run", "operator_name")
    op.drop_column("worktime_scheduler_run", "operator_uid")
    op.drop_column("worktime_scheduler_run", "company_id")
    op.drop_column("worktime_scheduler_run", "trigger_type")
