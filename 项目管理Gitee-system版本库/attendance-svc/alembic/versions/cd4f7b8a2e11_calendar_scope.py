"""calendar scope

Revision ID: cd4f7b8a2e11
Revises: 8b7c3f2a91d4
Create Date: 2026-12-05
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "cd4f7b8a2e11"
down_revision: Union[str, Sequence[str], None] = "8b7c3f2a91d4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "company_calendar_date",
        sa.Column(
            "scope_type",
            sa.String(length=32),
            nullable=False,
            server_default="COMPANY",
        ),
    )
    op.add_column(
        "company_calendar_date",
        sa.Column(
            "scopes",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'[]'"),
        ),
    )
    op.add_column(
        "company_calendar_date",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )


def downgrade() -> None:
    op.drop_column("company_calendar_date", "updated_at")
    op.drop_column("company_calendar_date", "scopes")
    op.drop_column("company_calendar_date", "scope_type")
