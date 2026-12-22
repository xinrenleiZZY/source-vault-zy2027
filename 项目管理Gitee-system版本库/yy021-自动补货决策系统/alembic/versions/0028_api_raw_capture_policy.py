"""add policy metadata to api_raw_responses

Revision ID: 0028_api_raw_capture_policy
Revises: 0027_advance_add_fc_transfers
Create Date: 2026-12-02
"""

import sqlalchemy as sa
from alembic import op


revision = "0028_api_raw_capture_policy"
down_revision = "0027_advance_add_fc_transfers"
branch_labels = None
depends_on = None

TABLE = "api_raw_responses"


def upgrade() -> None:
    columns = {
        column["name"]
        for column in sa.inspect(op.get_bind()).get_columns(TABLE)
    }
    additions = {
        "capture_reason": sa.Column(
            "capture_reason",
            sa.String(length=32),
            nullable=False,
            server_default="legacy",
        ),
        "body_bytes": sa.Column("body_bytes", sa.BigInteger(), nullable=True),
        "content_hash": sa.Column("content_hash", sa.String(length=64), nullable=True),
        "archive_path": sa.Column("archive_path", sa.Text(), nullable=True),
        "is_truncated": sa.Column(
            "is_truncated",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    }
    for name, column in additions.items():
        if name not in columns:
            op.add_column(TABLE, column)

    indexes = {
        index["name"]
        for index in sa.inspect(op.get_bind()).get_indexes(TABLE)
    }
    if "idx_api_raw_capture_reason" not in indexes:
        op.create_index(
            "idx_api_raw_capture_reason",
            TABLE,
            ["capture_reason"],
        )
    if "idx_api_raw_content_hash" not in indexes:
        op.create_index(
            "idx_api_raw_content_hash",
            TABLE,
            ["content_hash"],
        )
    if "idx_api_raw_source_date_reason" not in indexes:
        op.create_index(
            "idx_api_raw_source_date_reason",
            TABLE,
            ["source", "fetch_date", "capture_reason"],
        )


def downgrade() -> None:
    op.drop_index("idx_api_raw_source_date_reason", table_name=TABLE)
    op.drop_index("idx_api_raw_content_hash", table_name=TABLE)
    op.drop_index("idx_api_raw_capture_reason", table_name=TABLE)
    op.drop_column(TABLE, "is_truncated")
    op.drop_column(TABLE, "archive_path")
    op.drop_column(TABLE, "content_hash")
    op.drop_column(TABLE, "body_bytes")
    op.drop_column(TABLE, "capture_reason")
