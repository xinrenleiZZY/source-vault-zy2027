"""Enable tenant-scoped PostgreSQL row level security."""
from __future__ import annotations

from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None

TENANT_TABLES = (
    "apps",
    "vms",
    "favorites",
    "user_presence",
    "visitor_events",
    "vm_connection_sessions",
    "notifications",
    "portal_announcement",
    "portal_announcement_recipient",
    "iam_resource_grant",
    "iam_account_upgrade_request",
    "iam_permission_import_exemption",
)


def upgrade() -> None:
    for table in TENANT_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
        op.execute(
            f"""
            CREATE POLICY tenant_isolation ON {table}
            USING (
                tenant_id = NULLIF(
                    current_setting('app.tenant_id', true), ''
                )::bigint
            )
            WITH CHECK (
                tenant_id = NULLIF(
                    current_setting('app.tenant_id', true), ''
                )::bigint
            )
            """
        )


def downgrade() -> None:
    for table in TENANT_TABLES:
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
