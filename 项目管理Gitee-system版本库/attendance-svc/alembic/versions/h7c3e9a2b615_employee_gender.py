"""employee gender

Revision ID: h7c3e9a2b615
Revises: g6b2d8e4f103
Create Date: 2026-12-24
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "h7c3e9a2b615"
down_revision: Union[str, Sequence[str], None] = "g6b2d8e4f103"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "employee_snapshot",
        sa.Column("gender", sa.String(length=16), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("employee_snapshot", "gender")
