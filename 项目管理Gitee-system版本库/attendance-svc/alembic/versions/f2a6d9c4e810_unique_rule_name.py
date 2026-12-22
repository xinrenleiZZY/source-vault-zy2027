"""unique schedule rule name per company

Revision ID: f2a6d9c4e810
Revises: e4c8a1f7b260
Create Date: 2026-12-09
"""

from typing import Sequence, Union

from alembic import op


revision: str = "f2a6d9c4e810"
down_revision: Union[str, Sequence[str], None] = "e4c8a1f7b260"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Preserve all historical rules while making duplicate display names unique.
    op.execute(
        """
        UPDATE schedule_rule
        SET rule_name = substr(
            rule_name || '（' || rule_code || '）',
            1,
            200
        )
        WHERE EXISTS (
            SELECT 1
            FROM schedule_rule AS duplicate
            WHERE duplicate.company_id = schedule_rule.company_id
              AND duplicate.rule_name = schedule_rule.rule_name
              AND duplicate.rule_id <> schedule_rule.rule_id
        )
        """
    )
    if op.get_bind().dialect.name == "sqlite":
        with op.batch_alter_table("schedule_rule") as batch_op:
            batch_op.create_unique_constraint(
                "uq_rule_company_name",
                ["company_id", "rule_name"],
            )
    else:
        op.create_unique_constraint(
            "uq_rule_company_name",
            "schedule_rule",
            ["company_id", "rule_name"],
        )


def downgrade() -> None:
    if op.get_bind().dialect.name == "sqlite":
        with op.batch_alter_table("schedule_rule") as batch_op:
            batch_op.drop_constraint(
                "uq_rule_company_name",
                type_="unique",
            )
    else:
        op.drop_constraint(
            "uq_rule_company_name",
            "schedule_rule",
            type_="unique",
        )
