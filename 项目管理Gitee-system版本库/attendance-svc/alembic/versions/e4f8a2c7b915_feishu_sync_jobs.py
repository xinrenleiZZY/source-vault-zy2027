"""feishu sync jobs

Revision ID: e4f8a2c7b915
Revises: d2e9f6b8a413
Create Date: 2026-12-19
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "e4f8a2c7b915"
down_revision: Union[str, Sequence[str], None] = "d2e9f6b8a413"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "feishu_sync_job",
        sa.Column("job_id", sa.String(36), primary_key=True),
        sa.Column("company_id", sa.String(64), nullable=False),
        sa.Column("connector_id", sa.String(64), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("created_by", sa.String(128), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("summary", sa.JSON(), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
    )
    for column in ("company_id", "connector_id", "status"):
        op.create_index(f"ix_feishu_sync_job_{column}", "feishu_sync_job", [column])
    op.create_index(
        "ix_feishu_sync_company_started",
        "feishu_sync_job",
        ["company_id", "started_at"],
    )
    op.create_index(
        "uq_feishu_sync_running_company",
        "feishu_sync_job",
        ["company_id"],
        unique=True,
        postgresql_where=sa.text("status = 'RUNNING'"),
        sqlite_where=sa.text("status = 'RUNNING'"),
    )


def downgrade() -> None:
    op.drop_table("feishu_sync_job")
