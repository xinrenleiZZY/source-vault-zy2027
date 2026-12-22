"""ai_evaluations 绑定计算结果

Revision ID: 0012_ai_eval_calc_id
Revises: 0011_semantic_verdict_src
Create Date: 2026-10-20

历史详情页需要按“哪一次计算”读取当日 AI 评估。原先只能按
(asin, calc_date) 关联，人工补跑 AI 时日期可能与计算日期错位。
新增 calculation_id；旧数据按同日同 ASIN 精确回填，新数据直接绑定。
"""

from alembic import op

revision = "0012_ai_eval_calc_id"
down_revision = "0011_semantic_verdict_src"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE ai_evaluations "
        "ADD COLUMN IF NOT EXISTS calculation_id BIGINT;"
    )
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint
                WHERE conname = 'fk_ai_evaluations_calculation_id'
            ) THEN
                ALTER TABLE ai_evaluations
                ADD CONSTRAINT fk_ai_evaluations_calculation_id
                FOREIGN KEY (calculation_id)
                REFERENCES calculation_results(id)
                ON DELETE SET NULL;
            END IF;
        END $$;
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_ai_evaluations_calculation_id "
        "ON ai_evaluations (calculation_id);"
    )
    # 兼容存量：同 ASIN、同计算日期的评估精确回填；无法精确匹配的保持 NULL
    op.execute(
        """
        UPDATE ai_evaluations a
        SET calculation_id = c.id
        FROM calculation_results c
        WHERE a.calculation_id IS NULL
          AND a.eval_type = 'purchase_advice'
          AND a.asin = c.asin
          AND a.calc_date = c.calc_date;
        """
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE ai_evaluations "
        "DROP CONSTRAINT IF EXISTS fk_ai_evaluations_calculation_id;"
    )
    op.execute("DROP INDEX IF EXISTS ix_ai_evaluations_calculation_id;")
    op.execute(
        "ALTER TABLE ai_evaluations DROP COLUMN IF EXISTS calculation_id;"
    )
