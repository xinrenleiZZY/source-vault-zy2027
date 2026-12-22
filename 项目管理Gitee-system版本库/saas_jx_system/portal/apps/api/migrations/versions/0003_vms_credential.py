"""Add VM credential cipher fields."""
from __future__ import annotations

from alembic import op

from migrations.sql_utils import run_sql_file

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    run_sql_file("一期_08_vms_credential.sql")


def downgrade() -> None:
    op.execute("ALTER TABLE vms DROP CONSTRAINT IF EXISTS ck_vms_password_cipher_format")
    op.execute("ALTER TABLE vms DROP CONSTRAINT IF EXISTS ck_vms_password_exclusive")
    op.execute("ALTER TABLE vms DROP COLUMN IF EXISTS password_cipher")
    op.execute("ALTER TABLE vms DROP COLUMN IF EXISTS password_key_version")
    op.execute("ALTER TABLE vms DROP COLUMN IF EXISTS password_updated_at")

