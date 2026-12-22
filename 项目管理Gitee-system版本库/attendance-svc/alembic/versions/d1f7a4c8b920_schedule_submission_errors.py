"""schedule submission error records

Revision ID: d1f7a4c8b920
Revises: d6a8f1b2c304
Create Date: 2026-12-08
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d1f7a4c8b920"
down_revision: Union[str, Sequence[str], None] = "d6a8f1b2c304"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "schedule_submission",
        sa.Column(
            "errors",
            sa.JSON(),
            nullable=False,
            server_default="[]",
        ),
    )
    op.add_column(
        "schedule_submission",
        sa.Column(
            "write_result",
            sa.JSON(),
            nullable=False,
            server_default="{}",
        ),
    )


def downgrade() -> None:
    op.drop_column("schedule_submission", "write_result")
    op.drop_column("schedule_submission", "errors")
