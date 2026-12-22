"""Add leader leases for schedulers and snapshot sync.

Revision ID: 20261106_0006
Revises: 20261106_0005
"""

from alembic import op


revision = "20261106_0006"
down_revision = "20261106_0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS ops.runtime_leases (
            role        TEXT PRIMARY KEY,
            owner_token TEXT NOT NULL,
            expires_at  BIGINT NOT NULL,
            updated_at  BIGINT NOT NULL
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS ops.runtime_leases")
