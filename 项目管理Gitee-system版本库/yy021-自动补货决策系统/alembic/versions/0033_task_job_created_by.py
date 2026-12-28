"""add task creator login account

Revision ID: 0033_task_job_created_by
Revises: 0032_calculation_data_version
Create Date: 2026-12-14
"""

import sqlalchemy as sa
from alembic import op


revision = "0033_task_job_created_by"
down_revision = "0032_calculation_data_version"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    columns = {column["name"] for column in inspector.get_columns("task_jobs")}
    if "created_by" not in columns:
        op.add_column(
            "task_jobs",
            sa.Column(
                "created_by",
                sa.String(length=100),
                nullable=True,
                comment="任务创建人登录账号（认证上下文写入）",
            ),
        )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_task_jobs_created_by ON task_jobs (created_by)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_task_jobs_created_by")
    inspector = sa.inspect(op.get_bind())
    columns = {column["name"] for column in inspector.get_columns("task_jobs")}
    if "created_by" in columns:
        op.drop_column("task_jobs", "created_by")
