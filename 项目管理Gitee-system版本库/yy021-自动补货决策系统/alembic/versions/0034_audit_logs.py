"""add system audit logs

Revision ID: 0034_audit_logs
Revises: 0033_task_job_created_by
Create Date: 2026-12-15
"""

import sqlalchemy as sa
from alembic import op


revision = "0034_audit_logs"
down_revision = "0033_task_job_created_by"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # API 启动时的 create_all 可能已经建出新表；迁移需保持幂等，避免 duplicate table。
    inspector = sa.inspect(op.get_bind())
    tables = set(inspector.get_table_names())

    if "audit_visitor_logs" not in tables:
        op.create_table(
            "audit_visitor_logs",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("occurred_at", sa.DateTime(), nullable=False),
            sa.Column("request_id", sa.String(64)),
            sa.Column("actor_user_id", sa.Integer()),
            sa.Column("username", sa.String(100)),
            sa.Column("display_name", sa.String(100)),
            sa.Column("actor_type", sa.String(20), nullable=False, server_default="user"),
            sa.Column("event_type", sa.String(30), nullable=False),
            sa.Column("channel", sa.String(20), nullable=False, server_default="web"),
            sa.Column("app_code", sa.String(50)),
            sa.Column("app_name", sa.String(100)),
            sa.Column("method", sa.String(10)),
            sa.Column("path", sa.String(300), nullable=False),
            sa.Column("client_ip", sa.String(64)),
            sa.Column("user_agent", sa.String(300)),
            sa.Column("status_code", sa.Integer()),
            sa.Column("duration_ms", sa.Integer()),
            sa.Column("result", sa.String(20)),
            sa.Column("session_ref", sa.String(64)),
            sa.Column("detail_json", sa.Text()),
        )
    existing_indexes = {
        item["name"] for item in sa.inspect(op.get_bind()).get_indexes("audit_visitor_logs")
    } if "audit_visitor_logs" in tables else set()
    for column in ("occurred_at", "request_id", "actor_user_id", "username", "event_type",
                   "channel", "app_code", "path", "client_ip", "result"):
        index_name = f"ix_audit_visitor_logs_{column}"
        if index_name not in existing_indexes:
            op.create_index(index_name, "audit_visitor_logs", [column])

    if "audit_operation_logs" not in tables:
        op.create_table(
            "audit_operation_logs",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("occurred_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("request_id", sa.String(64)),
            sa.Column("actor_user_id", sa.Integer()),
            sa.Column("username", sa.String(100)),
            sa.Column("display_name", sa.String(100)),
            sa.Column("channel", sa.String(20), nullable=False, server_default="web"),
            sa.Column("module_code", sa.String(50)),
            sa.Column("module_name", sa.String(100)),
            sa.Column("action_code", sa.String(80)),
            sa.Column("action_name", sa.String(100)),
            sa.Column("description", sa.Text()),
            sa.Column("resource_type", sa.String(50)),
            sa.Column("resource_id", sa.String(200)),
            sa.Column("resource_name", sa.String(300)),
            sa.Column("job_id", sa.String(64)),
            sa.Column("result", sa.String(20), nullable=False),
            sa.Column("error_message", sa.Text()),
            sa.Column("client_ip", sa.String(64)),
            sa.Column("user_agent", sa.String(300)),
            sa.Column("before_json", sa.Text()),
            sa.Column("after_json", sa.Text()),
        )
    existing_indexes = {
        item["name"] for item in sa.inspect(op.get_bind()).get_indexes("audit_operation_logs")
    } if "audit_operation_logs" in tables else set()
    for column in ("occurred_at", "request_id", "actor_user_id", "username", "channel",
                   "module_code", "module_name", "action_code", "resource_type",
                   "resource_id", "job_id", "result"):
        index_name = f"ix_audit_operation_logs_{column}"
        if index_name not in existing_indexes:
            op.create_index(index_name, "audit_operation_logs", [column])

    if "audit_minute_stats" not in tables:
        op.create_table(
            "audit_minute_stats",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("bucket_at", sa.DateTime(), nullable=False),
            sa.Column("username", sa.String(100)),
            sa.Column("channel", sa.String(20), nullable=False),
            sa.Column("path", sa.String(300), nullable=False),
            sa.Column("method", sa.String(10)),
            sa.Column("status_code", sa.Integer()),
            sa.Column("request_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("duration_sum_ms", sa.BigInteger(), nullable=False, server_default="0"),
            sa.Column("duration_max_ms", sa.Integer(), nullable=False, server_default="0"),
            sa.UniqueConstraint(
                "bucket_at", "username", "channel", "path", "method", "status_code",
                name="uq_audit_minute_dimension",
            ),
        )
    existing_indexes = {
        item["name"] for item in sa.inspect(op.get_bind()).get_indexes("audit_minute_stats")
    } if "audit_minute_stats" in tables else set()
    for index_name, columns in (
        ("ix_audit_minute_stats_bucket_at", ["bucket_at"]),
        ("ix_audit_minute_stats_username", ["username"]),
        ("ix_audit_minute_stats_channel", ["channel"]),
    ):
        if index_name not in existing_indexes:
            op.create_index(index_name, "audit_minute_stats", columns)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS audit_minute_stats")
    op.execute("DROP TABLE IF EXISTS audit_operation_logs")
    op.execute("DROP TABLE IF EXISTS audit_visitor_logs")
