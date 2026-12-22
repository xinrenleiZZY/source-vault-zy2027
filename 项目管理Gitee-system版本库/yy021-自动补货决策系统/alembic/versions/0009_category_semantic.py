"""纸质印刷类二级分类语义分析表 category_semantic_classifications

Revision ID: 0009_category_semantic
Revises: 0008_export_jobs
Create Date: 2026-10-15

新增 category_semantic_classifications：AI 判定「一级分类=纸质印刷类」的产品
是否为「纸灯笼类」，命中者写 products.sub_category='纸灯笼'，
使 resolve_lead_time 命中 category_leadtimes 的（纸质印刷类, 纸灯笼）工期。
使用 IF NOT EXISTS，可在既有库上重复执行。
"""

from alembic import op

revision = "0009_category_semantic"
down_revision = "0008_export_jobs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS category_semantic_classifications (
            asin VARCHAR(20) PRIMARY KEY,
            listing_title TEXT,
            level1_category VARCHAR(50),
            semantic_level2 VARCHAR(20),
            applied_sub_category VARCHAR(50),
            lead_time_days INTEGER,
            updated_at TIMESTAMP NOT NULL DEFAULT now()
        );
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_category_semantic_level2 "
        "ON category_semantic_classifications (semantic_level2);"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS category_semantic_classifications;")
