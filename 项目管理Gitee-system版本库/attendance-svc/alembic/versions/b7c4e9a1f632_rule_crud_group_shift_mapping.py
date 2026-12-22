"""rule crud support and attendance group shift mapping

Revision ID: b7c4e9a1f632
Revises: f3b8d1c6a204
Create Date: 2026-12-07
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b7c4e9a1f632"
down_revision: Union[str, Sequence[str], None] = "f3b8d1c6a204"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "attendance_group_shift_snapshot",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("company_id", sa.String(length=64), nullable=False),
        sa.Column(
            "attendance_group_id",
            sa.String(length=128),
            nullable=False,
        ),
        sa.Column("shift_id", sa.String(length=128), nullable=False),
        sa.Column(
            "source_updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "company_id",
            "attendance_group_id",
            "shift_id",
            name="uq_group_shift_company",
        ),
    )
    op.create_index(
        op.f("ix_attendance_group_shift_snapshot_company_id"),
        "attendance_group_shift_snapshot",
        ["company_id"],
        unique=False,
    )
    op.create_index(
        op.f(
            "ix_attendance_group_shift_snapshot_attendance_group_id"
        ),
        "attendance_group_shift_snapshot",
        ["attendance_group_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_attendance_group_shift_snapshot_shift_id"),
        "attendance_group_shift_snapshot",
        ["shift_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_attendance_group_shift_snapshot_shift_id"),
        table_name="attendance_group_shift_snapshot",
    )
    op.drop_index(
        op.f(
            "ix_attendance_group_shift_snapshot_attendance_group_id"
        ),
        table_name="attendance_group_shift_snapshot",
    )
    op.drop_index(
        op.f("ix_attendance_group_shift_snapshot_company_id"),
        table_name="attendance_group_shift_snapshot",
    )
    op.drop_table("attendance_group_shift_snapshot")
