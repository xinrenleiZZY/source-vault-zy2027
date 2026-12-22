"""记录参数修改请求来源（IP / User-Agent）

Revision ID: 0013_config_audit_meta
Revises: 0012_ai_eval_calc_id
Create Date: 2026-10-21
"""

from alembic import op

revision = "0013_config_audit_meta"
down_revision = "0012_ai_eval_calc_id"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE config_audit_logs ADD COLUMN IF NOT EXISTS client_ip VARCHAR(64)")
    op.execute("ALTER TABLE config_audit_logs ADD COLUMN IF NOT EXISTS user_agent VARCHAR(300)")


def downgrade() -> None:
    op.execute("ALTER TABLE config_audit_logs DROP COLUMN IF EXISTS user_agent")
    op.execute("ALTER TABLE config_audit_logs DROP COLUMN IF EXISTS client_ip")
