"""rule and binding metadata

Revision ID: c9e5a2f7d310
Revises: b7c4e9a1f632
Create Date: 2026-12-08
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c9e5a2f7d310"
down_revision: Union[str, Sequence[str], None] = "b7c4e9a1f632"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "schedule_rule",
        sa.Column("note", sa.Text(), nullable=False, server_default=""),
    )
    op.add_column(
        "schedule_rule",
        sa.Column(
            "created_by",
            sa.String(length=120),
            nullable=False,
            server_default="",
        ),
    )
    op.add_column(
        "schedule_rule",
        sa.Column(
            "updated_by",
            sa.String(length=120),
            nullable=False,
            server_default="",
        ),
    )
    op.execute(
        "UPDATE schedule_rule SET created_by = COALESCE(("
        "SELECT COALESCE(NULLIF(a.operator_name, ''), a.portal_uid) "
        "FROM audit_event a "
        "WHERE a.object_type = 'schedule_rule' "
        "AND a.object_id = schedule_rule.rule_id "
        "AND a.action = 'rule.create' "
        "ORDER BY a.created_at LIMIT 1), 'system')"
    )
    op.execute(
        "UPDATE schedule_rule SET updated_by = COALESCE(("
        "SELECT COALESCE(NULLIF(a.operator_name, ''), a.portal_uid) "
        "FROM audit_event a "
        "WHERE a.object_type = 'schedule_rule' "
        "AND a.object_id = schedule_rule.rule_id "
        "ORDER BY a.created_at DESC LIMIT 1), created_by)"
    )

    op.add_column(
        "rule_binding",
        sa.Column("note", sa.Text(), nullable=False, server_default=""),
    )
    op.add_column(
        "rule_binding",
        sa.Column(
            "created_by",
            sa.String(length=120),
            nullable=False,
            server_default="",
        ),
    )
    op.add_column(
        "rule_binding",
        sa.Column(
            "updated_by",
            sa.String(length=120),
            nullable=False,
            server_default="",
        ),
    )
    op.add_column(
        "rule_binding",
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.add_column(
        "rule_binding",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.execute(
        "UPDATE rule_binding SET created_at = COALESCE(("
        "SELECT MIN(a.created_at) FROM audit_event a "
        "WHERE a.object_type = 'rule_binding' "
        "AND a.object_id = rule_binding.binding_id "
        "AND a.action = 'binding.create'), created_at)"
    )
    op.execute(
        "UPDATE rule_binding SET created_by = COALESCE(("
        "SELECT COALESCE(NULLIF(a.operator_name, ''), a.portal_uid) "
        "FROM audit_event a "
        "WHERE a.object_type = 'rule_binding' "
        "AND a.object_id = rule_binding.binding_id "
        "AND a.action = 'binding.create' "
        "ORDER BY a.created_at LIMIT 1), 'system')"
    )
    op.execute(
        "UPDATE rule_binding SET updated_at = COALESCE(("
        "SELECT MAX(a.created_at) FROM audit_event a "
        "WHERE a.object_type = 'rule_binding' "
        "AND a.object_id = rule_binding.binding_id), created_at)"
    )
    op.execute(
        "UPDATE rule_binding SET updated_by = COALESCE(("
        "SELECT COALESCE(NULLIF(a.operator_name, ''), a.portal_uid) "
        "FROM audit_event a "
        "WHERE a.object_type = 'rule_binding' "
        "AND a.object_id = rule_binding.binding_id "
        "ORDER BY a.created_at DESC LIMIT 1), created_by)"
    )


def downgrade() -> None:
    op.drop_column("rule_binding", "updated_at")
    op.drop_column("rule_binding", "created_at")
    op.drop_column("rule_binding", "updated_by")
    op.drop_column("rule_binding", "created_by")
    op.drop_column("rule_binding", "note")
    op.drop_column("schedule_rule", "updated_by")
    op.drop_column("schedule_rule", "created_by")
    op.drop_column("schedule_rule", "note")
