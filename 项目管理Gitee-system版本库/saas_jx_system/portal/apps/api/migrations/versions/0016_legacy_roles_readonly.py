"""Freeze the remaining legacy role tables after the IAM cutover."""
from __future__ import annotations

from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("roles", "user_roles"):
        op.execute(f"DROP TRIGGER IF EXISTS trg_{table}_readonly ON {table}")
        op.execute(
            f"""
            CREATE TRIGGER trg_{table}_readonly
            BEFORE INSERT OR UPDATE OR DELETE ON {table}
            FOR EACH ROW EXECUTE FUNCTION fn_block_legacy_resource_role_write()
            """
        )


def downgrade() -> None:
    for table in ("roles", "user_roles"):
        op.execute(f"DROP TRIGGER IF EXISTS trg_{table}_readonly ON {table}")
