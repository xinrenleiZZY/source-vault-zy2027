"""system configuration robots approvers and submission operator

Revision ID: f3b8d1c6a204
Revises: e2a6c9d4f731
Create Date: 2026-12-07
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f3b8d1c6a204"
down_revision: Union[str, Sequence[str], None] = "e2a6c9d4f731"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "feishu_connector",
        sa.Column(
            "is_default",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.create_index(
        op.f("ix_feishu_connector_is_default"),
        "feishu_connector",
        ["is_default"],
        unique=False,
    )
    op.execute(
        "UPDATE feishu_connector SET is_default = true "
        "WHERE created_at = ("
        "SELECT MIN(source.created_at) FROM feishu_connector source "
        "WHERE source.company_id = feishu_connector.company_id"
        ")"
    )
    op.create_index(
        "uq_feishu_connector_company_default",
        "feishu_connector",
        ["company_id"],
        unique=True,
        postgresql_where=sa.text("is_default = true"),
        sqlite_where=sa.text("is_default = 1"),
    )

    op.add_column(
        "schedule_submission",
        sa.Column("operator_user_id", sa.String(length=128), nullable=True),
    )
    op.add_column(
        "schedule_submission",
        sa.Column("operator_name", sa.String(length=200), nullable=True),
    )

    op.create_table(
        "schedule_approver",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("company_id", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.String(length=128), nullable=False),
        sa.Column("user_name", sa.String(length=200), nullable=False),
        sa.Column("group_ids", sa.JSON(), nullable=False),
        sa.Column("group_names", sa.JSON(), nullable=False),
        sa.Column(
            "source_connector_id",
            sa.String(length=64),
            nullable=True,
        ),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("is_selected", sa.Boolean(), nullable=False),
        sa.Column("synced_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "company_id",
            "user_id",
            name="uq_schedule_approver_company_user",
        ),
    )
    op.create_index(
        op.f("ix_schedule_approver_company_id"),
        "schedule_approver",
        ["company_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_schedule_approver_status"),
        "schedule_approver",
        ["status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_schedule_approver_is_selected"),
        "schedule_approver",
        ["is_selected"],
        unique=False,
    )
    op.create_index(
        "uq_schedule_approver_company_selected",
        "schedule_approver",
        ["company_id"],
        unique=True,
        postgresql_where=sa.text("is_selected = true"),
        sqlite_where=sa.text("is_selected = 1"),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_schedule_approver_company_selected",
        table_name="schedule_approver",
    )
    op.drop_index(
        op.f("ix_schedule_approver_is_selected"),
        table_name="schedule_approver",
    )
    op.drop_index(
        op.f("ix_schedule_approver_status"),
        table_name="schedule_approver",
    )
    op.drop_index(
        op.f("ix_schedule_approver_company_id"),
        table_name="schedule_approver",
    )
    op.drop_table("schedule_approver")
    op.drop_column("schedule_submission", "operator_name")
    op.drop_column("schedule_submission", "operator_user_id")
    op.drop_index(
        "uq_feishu_connector_company_default",
        table_name="feishu_connector",
    )
    op.drop_index(
        op.f("ix_feishu_connector_is_default"),
        table_name="feishu_connector",
    )
    op.drop_column("feishu_connector", "is_default")
