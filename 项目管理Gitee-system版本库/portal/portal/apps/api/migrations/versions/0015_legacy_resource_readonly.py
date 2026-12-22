"""Freeze legacy app_roles/vm_roles after IAM resource-grant cutover."""
from __future__ import annotations

from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE OR REPLACE FUNCTION fn_block_legacy_resource_role_write()
        RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION
                '% is read-only after IAM resource-grant cutover',
                TG_TABLE_NAME
                USING ERRCODE = '55000';
        END $$;
        """
    )
    for table in ("app_roles", "vm_roles"):
        op.execute(
            f"DROP TRIGGER IF EXISTS trg_{table}_readonly ON {table}"
        )
        op.execute(
            f"""
            CREATE TRIGGER trg_{table}_readonly
            BEFORE INSERT OR UPDATE ON {table}
            FOR EACH ROW EXECUTE FUNCTION fn_block_legacy_resource_role_write()
            """
        )


def downgrade() -> None:
    for table in ("app_roles", "vm_roles"):
        op.execute(f"DROP TRIGGER IF EXISTS trg_{table}_readonly ON {table}")
    op.execute("DROP FUNCTION IF EXISTS fn_block_legacy_resource_role_write()")
