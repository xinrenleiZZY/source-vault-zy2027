"""employee job title

Revision ID: c0d4e8f1a732
Revises: b9e2f7a4c631
Create Date: 2026-12-18
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "c0d4e8f1a732"
down_revision: Union[str, Sequence[str], None] = "b9e2f7a4c631"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "employee_snapshot",
        sa.Column("job_title", sa.String(length=200), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("employee_snapshot", "job_title")
