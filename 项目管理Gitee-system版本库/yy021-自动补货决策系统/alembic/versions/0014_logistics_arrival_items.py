"""物流实时库全量货件到货记录

Revision ID: 0014_logistics_arrival
Revises: 0013_config_audit_meta
Create Date: 2026-10-29
"""

from alembic import op

revision = "0014_logistics_arrival"
down_revision = "0013_config_audit_meta"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS logistics_arrival_items (
            id BIGSERIAL PRIMARY KEY,
            asin VARCHAR(20) NOT NULL,
            product_name TEXT,
            shipment_id VARCHAR(128) NOT NULL,
            quantity VARCHAR(64),
            arrival_date DATE NOT NULL,
            source_run_id VARCHAR(64),
            logic_version VARCHAR(255),
            synced_at TIMESTAMP NOT NULL DEFAULT now(),
            CONSTRAINT uq_logistics_arrival_asin_shipment_date
                UNIQUE (asin, shipment_id, arrival_date)
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_logistics_arrival_items_asin "
        "ON logistics_arrival_items (asin)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_logistics_arrival_items_shipment_id "
        "ON logistics_arrival_items (shipment_id)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_logistics_arrival_items_arrival_date "
        "ON logistics_arrival_items (arrival_date)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_logistics_arrival_items_source_run_id "
        "ON logistics_arrival_items (source_run_id)"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS logistics_arrival_items")
