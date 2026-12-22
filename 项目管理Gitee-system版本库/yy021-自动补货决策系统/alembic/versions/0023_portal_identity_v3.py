"""门户 JWT v3 身份键：uid + tenant_id

Revision ID: 0023_portal_identity_v3
Revises: 0022_product_weight_sources
Create Date: 2026-11-26
"""

from alembic import op


revision = "0023_portal_identity_v3"
down_revision = "0022_product_weight_sources"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE portal_accounts "
        "ADD COLUMN IF NOT EXISTS portal_uid BIGINT"
    )
    op.execute(
        "ALTER TABLE portal_accounts "
        "ADD COLUMN IF NOT EXISTS portal_tenant_id BIGINT"
    )
    # 旧 user_id 与新 IAM uid 不是同一编号空间，不能直接回填。
    # 存量账号在首次使用 v3 JWT 登录时按用户名衔接并写入 uid + tenant_id。
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_portal_accounts_portal_uid "
        "ON portal_accounts (portal_uid)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_portal_accounts_portal_tenant_id "
        "ON portal_accounts (portal_tenant_id)"
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_portal_accounts_tenant_uid "
        "ON portal_accounts (portal_tenant_id, portal_uid)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_portal_accounts_tenant_uid")
    op.execute("DROP INDEX IF EXISTS ix_portal_accounts_portal_tenant_id")
    op.execute("DROP INDEX IF EXISTS ix_portal_accounts_portal_uid")
    op.execute("ALTER TABLE portal_accounts DROP COLUMN IF EXISTS portal_tenant_id")
    op.execute("ALTER TABLE portal_accounts DROP COLUMN IF EXISTS portal_uid")
