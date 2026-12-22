"""Tenantize applications, VMs and user activity records."""
from __future__ import annotations

from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in (
        "apps",
        "vms",
        "favorites",
        "user_presence",
        "visitor_events",
        "vm_connection_sessions",
    ):
        op.execute(
            f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS tenant_id bigint NOT NULL DEFAULT 1"
        )
        op.execute(f"UPDATE {table} SET tenant_id = 1 WHERE tenant_id IS NULL")

    op.execute("DROP INDEX IF EXISTS ix_apps_name")
    op.execute(
        "CREATE UNIQUE INDEX ix_apps_tenant_name ON apps (tenant_id, name)"
    )
    op.execute("DROP INDEX IF EXISTS ix_vms_name")
    op.execute(
        "CREATE UNIQUE INDEX ix_vms_tenant_name ON vms (tenant_id, name)"
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_apps_tenant_enabled ON apps (tenant_id, enabled, sort_order)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_vms_tenant_enabled ON vms (tenant_id, enabled, sort_order)")

    op.execute("ALTER TABLE favorites DROP CONSTRAINT IF EXISTS uq_favorite_user_resource")
    op.execute(
        """
        ALTER TABLE favorites
        ADD CONSTRAINT uq_favorite_tenant_user_resource
        UNIQUE (tenant_id, user_id, resource_type, resource_id)
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_favorite_tenant_user_type ON favorites (tenant_id, user_id, resource_type)")

    op.execute("ALTER TABLE user_presence DROP CONSTRAINT IF EXISTS uq_user_presence_session")
    op.execute(
        """
        ALTER TABLE user_presence
        ADD CONSTRAINT uq_user_presence_tenant_session
        UNIQUE (tenant_id, session_id)
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_user_presence_tenant_seen ON user_presence (tenant_id, last_seen)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_visitor_events_tenant_created ON visitor_events (tenant_id, created_at)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_vm_session_tenant_heartbeat ON vm_connection_sessions (tenant_id, vm_id, last_heartbeat_at)")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_vm_session_tenant_heartbeat")
    op.execute("DROP INDEX IF EXISTS ix_visitor_events_tenant_created")
    op.execute("ALTER TABLE user_presence DROP CONSTRAINT IF EXISTS uq_user_presence_tenant_session")
    op.execute(
        "ALTER TABLE user_presence ADD CONSTRAINT uq_user_presence_session UNIQUE (session_id)"
    )
    op.execute("ALTER TABLE favorites DROP CONSTRAINT IF EXISTS uq_favorite_tenant_user_resource")
    op.execute(
        "ALTER TABLE favorites ADD CONSTRAINT uq_favorite_user_resource UNIQUE (user_id, resource_type, resource_id)"
    )
    op.execute("DROP INDEX IF EXISTS ix_apps_tenant_name")
    op.execute("CREATE UNIQUE INDEX ix_apps_name ON apps (name)")
    op.execute("DROP INDEX IF EXISTS ix_vms_tenant_name")
    op.execute("CREATE UNIQUE INDEX ix_vms_name ON vms (name)")
    for table in (
        "vm_connection_sessions",
        "visitor_events",
        "user_presence",
        "favorites",
        "vms",
        "apps",
    ):
        op.execute(f"ALTER TABLE {table} DROP COLUMN IF EXISTS tenant_id")
