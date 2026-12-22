"""category_semantic_classifications 增加判定来源列

Revision ID: 0011_semantic_verdict_src
Revises: 0010_semantic_prompt_ver
Create Date: 2026-10-15

新增确定性规则：**范围内（一级分类=纸质印刷类）产品，品名含「灯笼」即判为纸灯笼**
（不调 AI）。为区分该规则与标题语义分析的结论，加 verdict_source 列：
product_name / ai。可在既有库上重复执行。
"""

from alembic import op

revision = "0011_semantic_verdict_src"
down_revision = "0010_semantic_prompt_ver"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE category_semantic_classifications "
        "ADD COLUMN IF NOT EXISTS verdict_source VARCHAR(20);"
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE category_semantic_classifications DROP COLUMN IF EXISTS verdict_source;"
    )
