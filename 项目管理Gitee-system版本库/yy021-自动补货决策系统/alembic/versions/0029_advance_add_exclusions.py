"""add old-product advance-add exclusion list

Revision ID: 0029_advance_add_exclusions
Revises: 0028_api_raw_capture_policy
Create Date: 2026-12-04
"""

import sqlalchemy as sa
from alembic import op

revision = "0029_advance_add_exclusions"
down_revision = "0028_api_raw_capture_policy"
branch_labels = None
depends_on = None

TABLE_NAME = "old_product_advance_add_exclusions"


def upgrade() -> None:
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if TABLE_NAME not in tables:
        op.create_table(
            TABLE_NAME,
            sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column("asin", sa.String(length=20), nullable=False),
            sa.Column(
                "created_at",
                sa.DateTime(),
                nullable=False,
                server_default=sa.func.now(),
            ),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("asin", name="uq_advance_add_exclusion_asin"),
        )
    op.execute(
        f'CREATE INDEX IF NOT EXISTS "ix_{TABLE_NAME}_asin" '
        f'ON "{TABLE_NAME}" ("asin")'
    )


def downgrade() -> None:
    op.execute(f'DROP TABLE IF EXISTS "{TABLE_NAME}" CASCADE')
