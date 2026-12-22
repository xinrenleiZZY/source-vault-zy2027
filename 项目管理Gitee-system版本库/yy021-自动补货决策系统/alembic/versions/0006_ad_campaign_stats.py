"""广告活动报表表 ad_campaign_stats（领星新版广告 ad_report/profile/campaign/index）

Revision ID: 0006_ad_campaign_stats
Revises: 0005_task_jobs
Create Date: 2026-10-10

新增 ad_campaign_stats：每日按广告档案 + 统计区间抓取的广告活动报表，接口 147 个字段 1:1 建列
（列名与接口字段名一致，全字段原样落库；数组/对象字段存 JSON 文本），另加派生列
asin / period_start / period_end / is_summary / raw_data / synced_at。
口径：数值列按数值落库，百分数字段（acos、*_percent 等）保留百分数原值（28.83 即 28.83%）。
全部使用 IF NOT EXISTS，可在既有库上重复执行。
"""

from alembic import op

revision = "0006_ad_campaign_stats"
down_revision = "0005_task_jobs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS ad_campaign_stats (
            id BIGSERIAL PRIMARY KEY,
            asin VARCHAR(16),
            period_start DATE NOT NULL,
            period_end DATE NOT NULL,
            is_summary BOOLEAN NOT NULL DEFAULT FALSE,
            raw_data TEXT,
            synced_at TIMESTAMP NOT NULL DEFAULT now(),
            profile_id VARCHAR(32),
            campaign_id VARCHAR(32),
            "key" VARCHAR(32),
            name TEXT,
            portfolio_id VARCHAR(32),
            portfolio_name TEXT,
            store_id VARCHAR(32),
            store_name TEXT,
            store_country TEXT,
            store_type TEXT,
            department_id VARCHAR(32),
            entity_level_hash TEXT,
            meta_uuid TEXT,
            step_budget_object_uuid TEXT,
            step_budget_template_uuid TEXT,
            state TEXT,
            service_status TEXT,
            serving_status TEXT,
            ads_type TEXT,
            sponsored_type TEXT,
            cost_type TEXT,
            targeting_type TEXT,
            creative_type TEXT,
            goal TEXT,
            tactic TEXT,
            timing_base_value TEXT,
            budget_type TEXT,
            budget_type_sc TEXT,
            bid_optimization TEXT,
            bidding_type TEXT,
            optimization_entity_type TEXT,
            optimization_rule_id TEXT,
            optimization_rule_criteria_value TEXT,
            optimization_rule_desc TEXT,
            site_restrictions_desc TEXT,
            recommends TEXT,
            "oaOrders_percent" TEXT,
            "oaSales_percent" TEXT,
            tags TEXT,
            rule_group_uuids TEXT,
            creative_asins TEXT,
            applied_templates TEXT,
            ad_group_creative_type TEXT,
            bidding TEXT,
            serving TEXT,
            surplus_budget TEXT,
            off_amazon_settings TEXT,
            site_restrictions TEXT,
            optimization_conditions TEXT,
            over_budget_data TEXT,
            is_apply_rule BOOLEAN,
            is_apply_time BOOLEAN,
            is_can_forecast BOOLEAN,
            start_date DATE,
            end_date DATE,
            campaign_budget_suggestion_start_date DATE,
            campaign_budget_suggestion_end_date DATE,
            creation_date TIMESTAMP,
            last_over_budget_at TIMESTAMP,
            update_ex_at TIMESTAMP,
            updated_at TIMESTAMP,
            spends DOUBLE PRECISION,
            sales DOUBLE PRECISION,
            acos DOUBLE PRECISION,
            roas DOUBLE PRECISION,
            orders DOUBLE PRECISION,
            ad_units DOUBLE PRECISION,
            impressions DOUBLE PRECISION,
            clicks DOUBLE PRECISION,
            ctr DOUBLE PRECISION,
            cvr DOUBLE PRECISION,
            cpc DOUBLE PRECISION,
            cpa DOUBLE PRECISION,
            unit_price DOUBLE PRECISION,
            budget DOUBLE PRECISION,
            daily_budget DOUBLE PRECISION,
            default_bid DOUBLE PRECISION,
            bid DOUBLE PRECISION,
            suggestion_budget DOUBLE PRECISION,
            target_type DOUBLE PRECISION,
            is_multi_ad_groups_enabled DOUBLE PRECISION,
            ad_group_creative_type_count DOUBLE PRECISION,
            avg_impressions_frequency DOUBLE PRECISION,
            avg_over_budget_time DOUBLE PRECISION,
            campaign_budget_suggestion_percent_time_in_budget DOUBLE PRECISION,
            top_of_search_impression_share DOUBLE PRECISION,
            direct_sales DOUBLE PRECISION,
            direct_orders DOUBLE PRECISION,
            direct_units DOUBLE PRECISION,
            direct_acos DOUBLE PRECISION,
            direct_roas DOUBLE PRECISION,
            direct_unit_price DOUBLE PRECISION,
            indirect_sales DOUBLE PRECISION,
            indirect_orders DOUBLE PRECISION,
            indirect_units DOUBLE PRECISION,
            indirect_acos DOUBLE PRECISION,
            indirect_roas DOUBLE PRECISION,
            indirect_unit_price DOUBLE PRECISION,
            branded_search DOUBLE PRECISION,
            bn_cvr DOUBLE PRECISION,
            bn_orders DOUBLE PRECISION,
            bn_sales DOUBLE PRECISION,
            bn_units DOUBLE PRECISION,
            bn_total_ad_clicks DOUBLE PRECISION,
            bn_total_ad_orders DOUBLE PRECISION,
            bn_total_ad_sales DOUBLE PRECISION,
            bn_total_ad_units DOUBLE PRECISION,
            complete_views DOUBLE PRECISION,
            video_5second_views DOUBLE PRECISION,
            video_5second_views_rate DOUBLE PRECISION,
            view_impressions DOUBLE PRECISION,
            cumulative_reach DOUBLE PRECISION,
            dpv DOUBLE PRECISION,
            dpv_clicks DOUBLE PRECISION,
            fist_quartile_views DOUBLE PRECISION,
            midpoint_views DOUBLE PRECISION,
            third_quartile_views DOUBLE PRECISION,
            unmutes DOUBLE PRECISION,
            vcpm DOUBLE PRECISION,
            vcpm_clicks DOUBLE PRECISION,
            vcpm_impressions DOUBLE PRECISION,
            vcpm_spends DOUBLE PRECISION,
            vctr DOUBLE PRECISION,
            vtr DOUBLE PRECISION,
            placement_home DOUBLE PRECISION,
            placement_product_page DOUBLE PRECISION,
            placement_rest_of_search DOUBLE PRECISION,
            placement_top DOUBLE PRECISION,
            timing_tactic_ads_type DOUBLE PRECISION,
            timing_tactic_entity_type DOUBLE PRECISION,
            spends_percent DOUBLE PRECISION,
            sales_percent DOUBLE PRECISION,
            orders_percent DOUBLE PRECISION,
            clicks_percent DOUBLE PRECISION,
            impressions_percent DOUBLE PRECISION,
            ad_units_percent DOUBLE PRECISION,
            view_impressions_percent DOUBLE PRECISION,
            direct_sales_percent DOUBLE PRECISION,
            direct_orders_percent DOUBLE PRECISION,
            direct_units_percent DOUBLE PRECISION,
            indirect_sales_percent DOUBLE PRECISION,
            indirect_orders_percent DOUBLE PRECISION,
            indirect_units_percent DOUBLE PRECISION,
            indirect_orders_of_orders_percent DOUBLE PRECISION,
            bn_orders_percentage DOUBLE PRECISION,
            bn_sales_percentage DOUBLE PRECISION,
            bn_units_percentage DOUBLE PRECISION,
            CONSTRAINT uq_ad_campaign_profile_campaign_period
                UNIQUE (profile_id, campaign_id, period_start, period_end)
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_ad_campaign_stats_asin ON ad_campaign_stats (asin)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_ad_campaign_stats_is_summary ON ad_campaign_stats (is_summary)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_ad_campaign_stats_profile_id ON ad_campaign_stats (profile_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_ad_campaign_stats_campaign_id ON ad_campaign_stats (campaign_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_ad_campaign_stats_period_start ON ad_campaign_stats (period_start)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_ad_campaign_stats_period_end ON ad_campaign_stats (period_end)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_ad_campaign_stats_asin_period ON ad_campaign_stats (asin, period_start, period_end)")


def downgrade() -> None:
    for idx in (
        "ix_ad_campaign_stats_asin",
        "ix_ad_campaign_stats_is_summary",
        "ix_ad_campaign_stats_profile_id",
        "ix_ad_campaign_stats_campaign_id",
        "ix_ad_campaign_stats_period_start",
        "ix_ad_campaign_stats_period_end",
        "ix_ad_campaign_stats_asin_period",
    ):
        op.execute(f"DROP INDEX IF EXISTS {idx}")
    op.execute("DROP TABLE IF EXISTS ad_campaign_stats")
