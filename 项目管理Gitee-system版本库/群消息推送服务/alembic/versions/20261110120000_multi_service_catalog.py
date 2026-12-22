"""multi-service catalog and robot-scoped personnel

Revision ID: 20261110120000
Revises: 20261008090000
Create Date: 2026-11-10 12:00:00
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261110120000"
down_revision = "20261008090000"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("send_batches") as batch_op:
        batch_op.add_column(
            sa.Column(
                "service_key",
                sa.Text(),
                server_default="shop-performance",
            )
        )
        batch_op.add_column(
            sa.Column(
                "service_name",
                sa.Text(),
                server_default="店铺绩效群消息推送服务",
            )
        )
        batch_op.create_index("idx_send_batches_service", ["service_key"])

    op.create_table(
        "robots",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("app_id", sa.Text(), server_default=""),
        sa.Column("app_secret_enc", sa.Text(), server_default=""),
        sa.Column("webhook_url_enc", sa.Text(), server_default=""),
        sa.Column("channel", sa.Text(), server_default="auto"),
        sa.Column("inherit_env", sa.Integer(), server_default="0"),
        sa.Column("enabled", sa.Integer(), server_default="1"),
        sa.Column("created_at", sa.Text()),
        sa.Column("updated_at", sa.Text()),
    )
    op.create_table(
        "push_services",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("service_key", sa.Text(), nullable=False, unique=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), server_default=""),
        sa.Column("implementation", sa.Text(), nullable=False),
        sa.Column("bot_id", sa.Integer()),
        sa.Column("default_chat_id", sa.Text(), server_default=""),
        sa.Column("groups_json", sa.Text(), server_default="[]"),
        sa.Column("config_json", sa.Text(), server_default="{}"),
        sa.Column("enabled", sa.Integer(), server_default="1"),
        sa.Column("created_at", sa.Text()),
        sa.Column("updated_at", sa.Text()),
    )
    op.create_table(
        "personnel",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("robot_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("user_id", sa.Text(), nullable=False),
        sa.Column("aliases_json", sa.Text(), server_default="[]"),
        sa.Column("enabled", sa.Integer(), server_default="1"),
        sa.Column("created_at", sa.Text()),
        sa.Column("updated_at", sa.Text()),
        sa.UniqueConstraint("robot_id", "name", name="uq_personnel_robot_name"),
    )
    op.create_index("idx_personnel_robot", "personnel", ["robot_id"])
    op.execute(
        "INSERT OR REPLACE INTO meta (key, value) VALUES ('schema_version', '3')"
    )


def downgrade() -> None:
    op.drop_index("idx_personnel_robot", table_name="personnel")
    op.drop_table("personnel")
    op.drop_table("push_services")
    op.drop_table("robots")
    with op.batch_alter_table("send_batches") as batch_op:
        batch_op.drop_index("idx_send_batches_service")
        batch_op.drop_column("service_name")
        batch_op.drop_column("service_key")
    op.execute(
        "INSERT OR REPLACE INTO meta (key, value) VALUES ('schema_version', '2')"
    )
