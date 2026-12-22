"""add analysis plans and dated plan reports

Revision ID: 0020_analysis_plans
Revises: 0019_station_risk_cooldown
Create Date: 2026-11-04
"""

from alembic import op


revision = "0020_analysis_plans"
down_revision = "0019_station_risk_cooldown"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS analysis_plans (
            id BIGSERIAL PRIMARY KEY,
            name VARCHAR(120) NOT NULL UNIQUE,
            product_level_mode VARCHAR(12) NOT NULL DEFAULT 'all',
            product_levels_json TEXT,
            life_cycle_mode VARCHAR(12) NOT NULL DEFAULT 'all',
            life_cycles_json TEXT,
            operator_mode VARCHAR(12) NOT NULL DEFAULT 'all',
            operators_json TEXT,
            category_mode VARCHAR(12) NOT NULL DEFAULT 'all',
            categories_json TEXT,
            asin_mode VARCHAR(12) NOT NULL DEFAULT 'all',
            asins_json TEXT,
            with_daily_report BOOLEAN NOT NULL DEFAULT TRUE,
            with_board_image BOOLEAN NOT NULL DEFAULT FALSE,
            created_by VARCHAR(100),
            updated_by VARCHAR(100),
            last_analyzed_at TIMESTAMP,
            created_at TIMESTAMP NOT NULL DEFAULT now(),
            updated_at TIMESTAMP NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_analysis_plans_name ON analysis_plans (name)")
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS analysis_plan_reports (
            id BIGSERIAL PRIMARY KEY,
            plan_id BIGINT NOT NULL REFERENCES analysis_plans(id) ON DELETE CASCADE,
            analysis_date DATE NOT NULL,
            data_date DATE,
            total_asins INTEGER NOT NULL DEFAULT 0,
            result_count INTEGER NOT NULL DEFAULT 0,
            immediate_count INTEGER NOT NULL DEFAULT 0,
            observe_count INTEGER NOT NULL DEFAULT 0,
            pause_count INTEGER NOT NULL DEFAULT 0,
            stockout_count INTEGER NOT NULL DEFAULT 0,
            overstock_count INTEGER NOT NULL DEFAULT 0,
            success_count INTEGER NOT NULL DEFAULT 0,
            failed_count INTEGER NOT NULL DEFAULT 0,
            summary_json TEXT,
            ai_summary TEXT,
            adopted BOOLEAN NOT NULL DEFAULT FALSE,
            adopted_at TIMESTAMP,
            adopted_by VARCHAR(100),
            adoption_note TEXT,
            source_job_id VARCHAR(32),
            created_at TIMESTAMP NOT NULL DEFAULT now(),
            updated_at TIMESTAMP NOT NULL DEFAULT now(),
            CONSTRAINT uq_analysis_plan_report_date UNIQUE (plan_id, analysis_date)
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_analysis_plan_reports_plan_id "
        "ON analysis_plan_reports (plan_id)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_analysis_plan_reports_analysis_date "
        "ON analysis_plan_reports (analysis_date)"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS analysis_plan_reports")
    op.execute("DROP TABLE IF EXISTS analysis_plans")
