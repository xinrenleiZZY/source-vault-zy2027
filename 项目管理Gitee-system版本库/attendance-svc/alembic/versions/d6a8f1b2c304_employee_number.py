"""add employee number

Revision ID: d6a8f1b2c304
Revises: c9e5a2f7d310
Create Date: 2026-12-08
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d6a8f1b2c304"
down_revision: Union[str, Sequence[str], None] = "c9e5a2f7d310"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "employee_snapshot",
        sa.Column("employee_no", sa.String(length=128), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("employee_snapshot", "employee_no")
