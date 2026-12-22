"""employee attendance membership

Revision ID: 8b7c3f2a91d4
Revises: 4170d7d6b01b
Create Date: 2026-12-05
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "8b7c3f2a91d4"
down_revision: Union[str, Sequence[str], None] = "4170d7d6b01b"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "employee_snapshot",
        sa.Column(
            "attendance_user_id",
            sa.String(length=128),
            nullable=True,
        ),
    )
    op.add_column(
        "employee_snapshot",
        sa.Column(
            "in_attendance",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
    )
    with op.batch_alter_table("employee_snapshot", schema=None) as batch_op:
        batch_op.alter_column(
            "attendance_group_id",
            existing_type=sa.String(length=128),
            nullable=True,
        )
        batch_op.create_index(
            batch_op.f("ix_employee_snapshot_in_attendance"),
            ["in_attendance"],
            unique=False,
        )


def downgrade() -> None:
    op.execute(
        "UPDATE employee_snapshot "
        "SET attendance_group_id = '' "
        "WHERE attendance_group_id IS NULL"
    )
    with op.batch_alter_table("employee_snapshot", schema=None) as batch_op:
        batch_op.drop_index(
            batch_op.f("ix_employee_snapshot_in_attendance")
        )
        batch_op.alter_column(
            "attendance_group_id",
            existing_type=sa.String(length=128),
            nullable=False,
        )
    op.drop_column("employee_snapshot", "in_attendance")
    op.drop_column("employee_snapshot", "attendance_user_id")
