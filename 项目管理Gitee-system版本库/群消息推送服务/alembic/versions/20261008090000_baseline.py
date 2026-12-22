"""baseline: 推送记录表 send_batches / meta（含 run_id）

Revision ID: 20261008090000
Revises:
Create Date: 2026-10-08 09:00:00

说明：
- 本项目数据层用标准库 sqlite3，因此迁移为手写；
- 基线结构必须与 app/db.py 的 SCHEMA 保持一致；
- 结构变更请新增迁移，不要直接改本文件（见 versions/README.md）。
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261008090000"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "meta",
        sa.Column("key", sa.Text(), primary_key=True),
        sa.Column("value", sa.Text()),
    )
    op.create_table(
        "send_batches",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("batch_no", sa.Text(), nullable=True),
        sa.Column("run_id", sa.Text(), nullable=True),
        sa.Column("title", sa.Text()),
        sa.Column("channel", sa.Text()),
        sa.Column("mode", sa.Text()),
        sa.Column("target", sa.Text()),
        sa.Column("target_name", sa.Text()),
        sa.Column("source", sa.Text()),
        sa.Column("status", sa.Text()),
        sa.Column("error", sa.Text()),
        sa.Column("message_id", sa.Text()),
        sa.Column("row_count", sa.Integer(), server_default="0"),
        sa.Column("account_count", sa.Integer(), server_default="0"),
        sa.Column("operator_count", sa.Integer(), server_default="0"),
        sa.Column("fee_total", sa.Float(), server_default="0"),
        sa.Column("outstanding_total", sa.Integer(), server_default="0"),
        sa.Column("severity_high", sa.Integer(), server_default="0"),
        sa.Column("severity_warn", sa.Integer(), server_default="0"),
        sa.Column("severity_good", sa.Integer(), server_default="0"),
        sa.Column("severity_unknown", sa.Integer(), server_default="0"),
        sa.Column("only_issues", sa.Integer(), server_default="0"),
        sa.Column("message_preview", sa.Text()),
        sa.Column("payload_json", sa.Text()),
        sa.Column("response_json", sa.Text()),
        sa.Column("elapsed_ms", sa.Integer(), server_default="0"),
        sa.Column("created_at", sa.Text()),
        sa.UniqueConstraint("batch_no", name="uq_send_batches_batch_no"),
    )
    op.create_index("idx_send_batches_created", "send_batches", ["created_at"])
    op.create_index("idx_send_batches_status", "send_batches", ["status"])
    op.create_index("idx_send_batches_run_id", "send_batches", ["run_id"])
    op.execute(
        "INSERT OR REPLACE INTO meta (key, value) VALUES ('schema_version', '2')"
    )


def downgrade() -> None:
    op.drop_index("idx_send_batches_run_id", table_name="send_batches")
    op.drop_index("idx_send_batches_status", table_name="send_batches")
    op.drop_index("idx_send_batches_created", table_name="send_batches")
    op.drop_table("send_batches")
    op.drop_table("meta")
