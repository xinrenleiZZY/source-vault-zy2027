"""worktime snapshots, scopes, rules and results

Revision ID: a8d1e6b4c2f0
Revises: f2a6d9c4e810
Create Date: 2026-12-17
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "a8d1e6b4c2f0"
down_revision: Union[str, Sequence[str], None] = "f2a6d9c4e810"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "worktime_raw_snapshot",
        sa.Column("snapshot_id", sa.String(36), primary_key=True),
        sa.Column("company_id", sa.String(64), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("source_type", sa.String(64), nullable=False),
        sa.Column("source_key", sa.String(160), nullable=False),
        sa.Column("request_payload", sa.JSON(), nullable=False),
        sa.Column("response_payload", sa.JSON(), nullable=False),
        sa.Column("payload_sha256", sa.String(64), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "company_id",
            "period_start",
            "period_end",
            "source_type",
            "source_key",
            "payload_sha256",
            name="uq_worktime_snapshot_payload",
        ),
    )
    for column in ("company_id", "period_start", "period_end", "source_type", "source_key", "payload_sha256"):
        op.create_index(f"ix_worktime_raw_snapshot_{column}", "worktime_raw_snapshot", [column])
    op.create_index(
        "ix_worktime_snapshot_period",
        "worktime_raw_snapshot",
        ["company_id", "period_start", "period_end", "source_type"],
    )

    op.create_table(
        "worktime_monthly_scope",
        sa.Column("scope_id", sa.String(36), primary_key=True),
        sa.Column("company_id", sa.String(64), nullable=False),
        sa.Column("effective_month", sa.Date(), nullable=False),
        sa.Column("scope_version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("group_ids", sa.JSON(), nullable=False),
        sa.Column("group_names", sa.JSON(), nullable=False),
        sa.Column("members", sa.JSON(), nullable=False),
        sa.Column("member_count", sa.Integer(), nullable=False),
        sa.Column("scope_sha256", sa.String(64), nullable=False),
        sa.Column("source_snapshot_ids", sa.JSON(), nullable=False),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("locked", sa.Boolean(), nullable=False),
        sa.Column("created_by", sa.String(128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "company_id",
            "effective_month",
            "scope_version",
            name="uq_worktime_scope_month_version",
        ),
    )
    for column in ("company_id", "effective_month", "status", "scope_sha256", "locked"):
        op.create_index(f"ix_worktime_monthly_scope_{column}", "worktime_monthly_scope", [column])
    op.create_index(
        "ix_worktime_scope_company_effective",
        "worktime_monthly_scope",
        ["company_id", "effective_month", "status"],
    )

    op.create_table(
        "worktime_approval_binding",
        sa.Column("binding_id", sa.String(36), primary_key=True),
        sa.Column("company_id", sa.String(64), nullable=False),
        sa.Column("category", sa.String(32), nullable=False),
        sa.Column("approval_code", sa.String(160), nullable=False),
        sa.Column("definition_name", sa.String(200), nullable=False),
        sa.Column("widget_mapping", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "company_id",
            "category",
            "approval_code",
            name="uq_worktime_approval_binding",
        ),
    )
    for column in ("company_id", "category", "approval_code", "status"):
        op.create_index(
            f"ix_worktime_approval_binding_{column}",
            "worktime_approval_binding",
            [column],
        )

    op.create_table(
        "worktime_rule_set",
        sa.Column("rule_set_id", sa.String(36), primary_key=True),
        sa.Column("company_id", sa.String(64), nullable=True),
        sa.Column("rule_code", sa.String(80), nullable=False),
        sa.Column("version", sa.String(40), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("rules", sa.JSON(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("created_by", sa.String(128), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "company_id",
            "rule_code",
            "version",
            name="uq_worktime_rule_version",
        ),
    )
    for column in ("company_id", "rule_code", "version", "status", "effective_from"):
        op.create_index(f"ix_worktime_rule_set_{column}", "worktime_rule_set", [column])

    op.create_table(
        "worktime_calculation_run",
        sa.Column("run_id", sa.String(36), primary_key=True),
        sa.Column("company_id", sa.String(64), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("scope_id", sa.String(36), nullable=True),
        sa.Column("rule_set_id", sa.String(36), nullable=True),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("source_snapshot_ids", sa.JSON(), nullable=False),
        sa.Column("source_counts", sa.JSON(), nullable=False),
        sa.Column("warnings", sa.JSON(), nullable=False),
        sa.Column("created_by", sa.String(128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["scope_id"], ["worktime_monthly_scope.scope_id"]),
        sa.ForeignKeyConstraint(["rule_set_id"], ["worktime_rule_set.rule_set_id"]),
    )
    for column in ("company_id", "period_start", "period_end", "scope_id", "rule_set_id", "status"):
        op.create_index(f"ix_worktime_calculation_run_{column}", "worktime_calculation_run", [column])
    op.create_index(
        "ix_worktime_run_company_period",
        "worktime_calculation_run",
        ["company_id", "period_start", "period_end", "status"],
    )

    op.create_table(
        "worktime_person_result",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("run_id", sa.String(36), nullable=False),
        sa.Column("company_id", sa.String(64), nullable=False),
        sa.Column("employee_id", sa.String(128), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("department", sa.String(200), nullable=False),
        sa.Column("job_title", sa.String(200), nullable=False),
        sa.Column("metrics", sa.JSON(), nullable=False),
        sa.Column("warning_codes", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["run_id"], ["worktime_calculation_run.run_id"]),
        sa.UniqueConstraint(
            "run_id",
            "employee_id",
            name="uq_worktime_result_run_employee",
        ),
    )
    for column in ("run_id", "company_id", "employee_id"):
        op.create_index(f"ix_worktime_person_result_{column}", "worktime_person_result", [column])


def downgrade() -> None:
    op.drop_table("worktime_person_result")
    op.drop_table("worktime_calculation_run")
    op.drop_table("worktime_rule_set")
    op.drop_table("worktime_approval_binding")
    op.drop_table("worktime_monthly_scope")
    op.drop_table("worktime_raw_snapshot")
