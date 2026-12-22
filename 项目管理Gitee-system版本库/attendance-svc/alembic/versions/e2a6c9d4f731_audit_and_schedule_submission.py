"""audit request fields and schedule submissions

Revision ID: e2a6c9d4f731
Revises: cd4f7b8a2e11
Create Date: 2026-12-05
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e2a6c9d4f731"
down_revision: Union[str, Sequence[str], None] = "cd4f7b8a2e11"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "audit_event",
        sa.Column(
            "operator_name",
            sa.String(length=200),
            nullable=False,
            server_default="",
        ),
    )
    op.add_column(
        "audit_event",
        sa.Column(
            "event_kind",
            sa.String(length=32),
            nullable=False,
            server_default="BUSINESS",
        ),
    )
    op.add_column(
        "audit_event",
        sa.Column("http_method", sa.String(length=16), nullable=True),
    )
    op.add_column(
        "audit_event",
        sa.Column("request_path", sa.String(length=500), nullable=True),
    )
    op.add_column(
        "audit_event",
        sa.Column("status_code", sa.Integer(), nullable=True),
    )
    op.add_column(
        "audit_event",
        sa.Column("ip_address", sa.String(length=128), nullable=True),
    )
    op.add_column(
        "audit_event",
        sa.Column("duration_ms", sa.Integer(), nullable=True),
    )
    op.create_index(
        op.f("ix_audit_event_event_kind"),
        "audit_event",
        ["event_kind"],
        unique=False,
    )
    op.add_column(
        "manual_schedule_override",
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "schedule_submission",
        sa.Column("submission_id", sa.String(length=64), nullable=False),
        sa.Column("company_id", sa.String(length=64), nullable=False),
        sa.Column("month", sa.String(length=7), nullable=False),
        sa.Column("run_id", sa.String(length=64), nullable=True),
        sa.Column("mode", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("employee_count", sa.Integer(), nullable=False),
        sa.Column("schedule_count", sa.Integer(), nullable=False),
        sa.Column("work_count", sa.Integer(), nullable=False),
        sa.Column("rest_count", sa.Integer(), nullable=False),
        sa.Column("checks", sa.JSON(), nullable=False),
        sa.Column("preview", sa.JSON(), nullable=False),
        sa.Column("created_by", sa.String(length=120), nullable=False),
        sa.Column(
            "created_by_name",
            sa.String(length=200),
            nullable=False,
            server_default="",
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("submission_id"),
    )
    op.create_index(
        op.f("ix_schedule_submission_company_id"),
        "schedule_submission",
        ["company_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_schedule_submission_month"),
        "schedule_submission",
        ["month"],
        unique=False,
    )
    op.create_index(
        op.f("ix_schedule_submission_status"),
        "schedule_submission",
        ["status"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_schedule_submission_status"),
        table_name="schedule_submission",
    )
    op.drop_index(
        op.f("ix_schedule_submission_month"),
        table_name="schedule_submission",
    )
    op.drop_index(
        op.f("ix_schedule_submission_company_id"),
        table_name="schedule_submission",
    )
    op.drop_table("schedule_submission")
    op.drop_index(
        op.f("ix_audit_event_event_kind"),
        table_name="audit_event",
    )
    op.drop_column("manual_schedule_override", "approved_at")
    op.drop_column("audit_event", "duration_ms")
    op.drop_column("audit_event", "ip_address")
    op.drop_column("audit_event", "status_code")
    op.drop_column("audit_event", "request_path")
    op.drop_column("audit_event", "http_method")
    op.drop_column("audit_event", "event_kind")
    op.drop_column("audit_event", "operator_name")
