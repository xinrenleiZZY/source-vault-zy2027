"""category_semantic_classifications 增加提示词版本列

Revision ID: 0010_semantic_prompt_ver
Revises: 0009_category_semantic
Create Date: 2026-10-15

提示词改了以后需要整批重跑判定。加 prompt_version 列（默认 0）后，
服务里把 PROMPT_VERSION +1 即可让旧记录全部视为待分析，自动重跑；
不使用 NOT NULL 之外的约束，可在既有库上重复执行。

注：alembic_version.version_num 是 VARCHAR(32)，revision id 必须 ≤32 字符。
"""

from alembic import op

revision = "0010_semantic_prompt_ver"
down_revision = "0009_category_semantic"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE category_semantic_classifications "
        "ADD COLUMN IF NOT EXISTS prompt_version INTEGER NOT NULL DEFAULT 0;"
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE category_semantic_classifications DROP COLUMN IF EXISTS prompt_version;"
    )
