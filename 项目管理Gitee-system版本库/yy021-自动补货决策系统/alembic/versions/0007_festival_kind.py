"""festival_calendar 增加 festival_kind（节日类型：季节类/普通）

Revision ID: 0007_festival_kind
Revises: 0006_ad_campaign_stats
Create Date: 2026-10-13

用途：把"季节类"（冬季类/夏季类/春季类/秋季类）落成显式字段，避免依赖节日名称后缀，
      防止节日改名后季节类分支失效。使用 IF NOT EXISTS，可在既有库重复执行。
"""

from alembic import op

revision = "0007_festival_kind"
down_revision = "0006_ad_campaign_stats"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE festival_calendar ADD COLUMN IF NOT EXISTS festival_kind VARCHAR(20)"
    )
    op.execute(
        "COMMENT ON COLUMN festival_calendar.festival_kind IS "
        "'节日类型：季节类=整季销售（冬季类/夏季类等）；空=普通节日'"
    )
    # 回填：名称以「类」结尾的季节类
    op.execute(
        "UPDATE festival_calendar SET festival_kind = '季节类'"
        " WHERE festival_kind IS NULL AND festival LIKE '%类'"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE festival_calendar DROP COLUMN IF EXISTS festival_kind")
