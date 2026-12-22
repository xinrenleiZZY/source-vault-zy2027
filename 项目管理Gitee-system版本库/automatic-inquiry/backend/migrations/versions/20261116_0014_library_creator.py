"""Persist creator attribution for image and phrase libraries.

Revision ID: 20261116_0014
Revises: 20261107_0013
"""

from alembic import op


revision = "20261116_0014"
down_revision = "20261107_0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Both API replicas run Alembic concurrently on first deploy. Serialize the
    # DDL so CREATE TABLE IF NOT EXISTS cannot race on PostgreSQL's type catalog.
    op.execute(
        "SELECT pg_advisory_xact_lock(hashtext('ais:20261116_0014')::bigint)"
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS ops.library_creator (
            resource_type    TEXT NOT NULL,
            resource_key     TEXT NOT NULL,
            created_by       TEXT NOT NULL DEFAULT '',
            created_by_name  TEXT NOT NULL DEFAULT '',
            created_at       BIGINT NOT NULL,
            updated_at       BIGINT NOT NULL,
            PRIMARY KEY (resource_type, resource_key)
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS ops.library_creator")
