"""employee feishu open id and union id

Revision ID: i8d4f0b3c726
Revises: h7c3e9a2b615
Create Date: 2026-12-24
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "i8d4f0b3c726"
down_revision: Union[str, Sequence[str], None] = "h7c3e9a2b615"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "employee_snapshot",
        sa.Column("open_id", sa.String(length=128), nullable=True),
    )
    op.add_column(
        "employee_snapshot",
        sa.Column("union_id", sa.String(length=128), nullable=True),
    )
    op.add_column(
        "employee_snapshot",
        sa.Column("open_id_app_id", sa.String(length=120), nullable=True),
    )
    op.add_column(
        "employee_snapshot",
        sa.Column("identity_synced_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("employee_snapshot", "identity_synced_at")
    op.drop_column("employee_snapshot", "open_id_app_id")
    op.drop_column("employee_snapshot", "union_id")
    op.drop_column("employee_snapshot", "open_id")
