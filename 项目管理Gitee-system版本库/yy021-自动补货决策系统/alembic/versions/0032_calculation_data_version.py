"""add calculation input version and inventory timestamp

Revision ID: 0032_calculation_data_version
Revises: 0031_multi_festival_cycle
Create Date: 2026-12-09
"""

import sqlalchemy as sa
from alembic import op


revision = "0032_calculation_data_version"
down_revision = "0031_multi_festival_cycle"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    columns = {column["name"] for column in inspector.get_columns("calculation_results")}
    additions = {
        "data_version": sa.Column("data_version", sa.Integer(), nullable=True),
        "input_captured_at": sa.Column("input_captured_at", sa.DateTime(), nullable=True),
        "inventory_snapshot_at": sa.Column("inventory_snapshot_at", sa.DateTime(), nullable=True),
        "input_snapshot_json": sa.Column("input_snapshot_json", sa.Text(), nullable=True),
    }
    for name, column in additions.items():
        if name not in columns:
            op.add_column("calculation_results", column)

    op.execute(
        sa.text(
            """
            UPDATE sync_schedules
            SET enabled = TRUE,
                interval_minutes = 30,
                next_run_at = COALESCE(next_run_at, CURRENT_TIMESTAMP + INTERVAL '30 seconds'),
                last_error = NULL
            WHERE sync_key = 'base_analysis'
            """
        )
    )


def downgrade() -> None:
    op.drop_column("calculation_results", "input_snapshot_json")
    op.drop_column("calculation_results", "inventory_snapshot_at")
    op.drop_column("calculation_results", "input_captured_at")
    op.drop_column("calculation_results", "data_version")
