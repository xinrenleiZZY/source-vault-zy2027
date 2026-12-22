"""Add cross-process browser identity leases.

Revision ID: 20261106_0004
Revises: 20261106_0003
"""

from alembic import op


revision = "20261106_0004"
down_revision = "20261106_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS ops.browser_identity_leases (
            identity_key TEXT PRIMARY KEY,
            account_id   TEXT NOT NULL,
            owner_token  TEXT NOT NULL,
            expires_at   BIGINT NOT NULL,
            updated_at   BIGINT NOT NULL
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS ops.browser_identity_leases")
