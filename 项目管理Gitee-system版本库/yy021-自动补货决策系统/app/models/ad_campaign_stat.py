# -*- coding: utf-8 -*-
"""广告活动报表表 — 领星新版广告 ad_report/profile/campaign/index 每日抓取落库

数据源：https://gw.lingxingerp.com/pb-newad-web/v2/ad_report/profile/campaign/index
功能：每日按广告档案（profile_ids）+ 统计区间抓取广告活动报表并**全字段原样落库**。
      接口返回的 data[0] 为汇总行（campaign_id/name 为空），data[1:] 每行对应一个 ASIN
      （ASIN 编码在 name 文本里，如 "…-B07K81R16X-juan"），acos 即广告 ACOS。

落库口径（147 个接口字段 1:1 建列，列名与接口字段名完全一致）：
  - 数值字段（含千分位/百分号字符串）→ DOUBLE PRECISION，按数值落库；
    `*_percent` / `acos` 等百分数字段保留百分数原值（acos=28.83 表示 28.83%）。
  - 数组/对象字段（tags、bidding、serving、surplus_budget 等）→ TEXT，存 JSON 原文。
  - 布尔字段（is_apply_rule / is_apply_time / is_can_forecast）→ BOOLEAN。
  - 日期字段 → DATE，日期时间字段 → TIMESTAMP（如 creation_date/last_over_budget_at）。
  - 其余文本字段（含 campaign_id / key / store_id / department_id 等大整数 ID）→ TEXT，避免精度丢失。
  - 任何字段的原始值都另存于 raw_data（整行 JSON 原文），保证不丢字段、可回溯。

派生列（接口没有、系统补充）：asin（从 name 提取的 ASIN）、period_start / period_end（统计区间）、
  is_summary（是否汇总行）、raw_data、synced_at（本系统写入时间）。

幂等：同一 (period_start, period_end) 先删旧数据再全量写入；唯一键
  (profile_id, campaign_id, period_start, period_end)（汇总行 profile_id/campaign_id 为空串）。
"""

from datetime import date, datetime

from sqlalchemy import (
    BigInteger, Boolean, Date, DateTime, Float, String, Text, UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class AdCampaignStat(Base):
    __tablename__ = "ad_campaign_stats"
    __table_args__ = (
        UniqueConstraint(
            "profile_id", "campaign_id", "period_start", "period_end",
            name="uq_ad_campaign_profile_campaign_period",
        ),
    )

    # ── 系统主键与派生列（非接口字段） ──
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    asin: Mapped[str | None] = mapped_column(String(16), index=True, comment="ASIN(从 name 文本提取)")
    period_start: Mapped[date] = mapped_column(Date, index=True, comment="统计区间起(源 report_date 左值)")
    period_end: Mapped[date] = mapped_column(Date, index=True, comment="统计区间止(源 report_date 右值)")
    is_summary: Mapped[bool] = mapped_column(Boolean, default=False, index=True, comment="是否汇总行(data[0])")
    raw_data: Mapped[str | None] = mapped_column(Text, comment="整行原始响应JSON")
    synced_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, comment="本系统写入时间")

    # ── 维度 / 文本标识（接口字段 1:1） ──
    profile_id: Mapped[str | None] = mapped_column(String(32), index=True)
    campaign_id: Mapped[str | None] = mapped_column(String(32), index=True)
    key: Mapped[str | None] = mapped_column(String(32))
    name: Mapped[str | None] = mapped_column(Text, comment="广告活动名称(含ASIN文本)")
    portfolio_id: Mapped[str | None] = mapped_column(String(32))
    portfolio_name: Mapped[str | None] = mapped_column(Text)
    store_id: Mapped[str | None] = mapped_column(String(32))
    store_name: Mapped[str | None] = mapped_column(Text)
    store_country: Mapped[str | None] = mapped_column(Text)
    store_type: Mapped[str | None] = mapped_column(Text)
    department_id: Mapped[str | None] = mapped_column(String(32))
    entity_level_hash: Mapped[str | None] = mapped_column(Text)
    meta_uuid: Mapped[str | None] = mapped_column(Text)
    step_budget_object_uuid: Mapped[str | None] = mapped_column(Text)
    step_budget_template_uuid: Mapped[str | None] = mapped_column(Text)

    # ── 状态 / 配置类文本 ──
    state: Mapped[str | None] = mapped_column(Text)
    service_status: Mapped[str | None] = mapped_column(Text)
    serving_status: Mapped[str | None] = mapped_column(Text)
    ads_type: Mapped[str | None] = mapped_column(Text)
    sponsored_type: Mapped[str | None] = mapped_column(Text)
    cost_type: Mapped[str | None] = mapped_column(Text)
    targeting_type: Mapped[str | None] = mapped_column(Text)
    creative_type: Mapped[str | None] = mapped_column(Text)
    goal: Mapped[str | None] = mapped_column(Text)
    tactic: Mapped[str | None] = mapped_column(Text)
    timing_base_value: Mapped[str | None] = mapped_column(Text)
    budget_type: Mapped[str | None] = mapped_column(Text)
    budget_type_sc: Mapped[str | None] = mapped_column(Text)
    bid_optimization: Mapped[str | None] = mapped_column(Text)
    bidding_type: Mapped[str | None] = mapped_column(Text)
    optimization_entity_type: Mapped[str | None] = mapped_column(Text)
    optimization_rule_id: Mapped[str | None] = mapped_column(Text)
    optimization_rule_criteria_value: Mapped[str | None] = mapped_column(Text)
    optimization_rule_desc: Mapped[str | None] = mapped_column(Text)
    site_restrictions_desc: Mapped[str | None] = mapped_column(Text)
    recommends: Mapped[str | None] = mapped_column(Text)
    oaOrders_percent: Mapped[str | None] = mapped_column(Text)  # noqa: N815 接口字段名原样保留
    oaSales_percent: Mapped[str | None] = mapped_column(Text)  # noqa: N815

    # ── 数组 / 对象字段（JSON 原文） ──
    tags: Mapped[str | None] = mapped_column(Text)
    rule_group_uuids: Mapped[str | None] = mapped_column(Text)
    creative_asins: Mapped[str | None] = mapped_column(Text)
    applied_templates: Mapped[str | None] = mapped_column(Text)
    ad_group_creative_type: Mapped[str | None] = mapped_column(Text)
    bidding: Mapped[str | None] = mapped_column(Text)
    serving: Mapped[str | None] = mapped_column(Text)
    surplus_budget: Mapped[str | None] = mapped_column(Text)
    off_amazon_settings: Mapped[str | None] = mapped_column(Text)
    site_restrictions: Mapped[str | None] = mapped_column(Text)
    optimization_conditions: Mapped[str | None] = mapped_column(Text)
    over_budget_data: Mapped[str | None] = mapped_column(Text)

    # ── 布尔字段 ──
    is_apply_rule: Mapped[bool | None] = mapped_column(Boolean)
    is_apply_time: Mapped[bool | None] = mapped_column(Boolean)
    is_can_forecast: Mapped[bool | None] = mapped_column(Boolean)

    # ── 日期 / 时间字段 ──
    start_date: Mapped[date | None] = mapped_column(Date, comment="活动开始日期")
    end_date: Mapped[date | None] = mapped_column(Date, comment="活动结束日期")
    campaign_budget_suggestion_start_date: Mapped[date | None] = mapped_column(Date)
    campaign_budget_suggestion_end_date: Mapped[date | None] = mapped_column(Date)
    creation_date: Mapped[datetime | None] = mapped_column(DateTime)
    last_over_budget_at: Mapped[datetime | None] = mapped_column(DateTime)
    update_ex_at: Mapped[datetime | None] = mapped_column(DateTime)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, comment="接口侧更新时间(源 updated_at)")

    # ── 核心数值指标 ──
    spends: Mapped[float | None] = mapped_column(Float, comment="广告花费$")
    sales: Mapped[float | None] = mapped_column(Float, comment="广告销售额$")
    acos: Mapped[float | None] = mapped_column(Float, comment="广告ACOS%(接口原值，28.83=28.83%)")
    roas: Mapped[float | None] = mapped_column(Float, comment="广告ROAS倍数")
    orders: Mapped[float | None] = mapped_column(Float, comment="广告订单数")
    ad_units: Mapped[float | None] = mapped_column(Float, comment="广告销量")
    impressions: Mapped[float | None] = mapped_column(Float)
    clicks: Mapped[float | None] = mapped_column(Float)
    ctr: Mapped[float | None] = mapped_column(Float, comment="点击率%")
    cvr: Mapped[float | None] = mapped_column(Float, comment="转化率%")
    cpc: Mapped[float | None] = mapped_column(Float)
    cpa: Mapped[float | None] = mapped_column(Float)
    unit_price: Mapped[float | None] = mapped_column(Float)
    budget: Mapped[float | None] = mapped_column(Float)
    daily_budget: Mapped[float | None] = mapped_column(Float)
    default_bid: Mapped[float | None] = mapped_column(Float)
    bid: Mapped[float | None] = mapped_column(Float)
    suggestion_budget: Mapped[float | None] = mapped_column(Float)
    target_type: Mapped[float | None] = mapped_column(Float)
    is_multi_ad_groups_enabled: Mapped[float | None] = mapped_column(Float)
    ad_group_creative_type_count: Mapped[float | None] = mapped_column(Float)
    avg_impressions_frequency: Mapped[float | None] = mapped_column(Float)
    avg_over_budget_time: Mapped[float | None] = mapped_column(Float)
    campaign_budget_suggestion_percent_time_in_budget: Mapped[float | None] = mapped_column(Float)
    top_of_search_impression_share: Mapped[float | None] = mapped_column(Float)

    # ── 直接/间接归因数值 ──
    direct_sales: Mapped[float | None] = mapped_column(Float)
    direct_orders: Mapped[float | None] = mapped_column(Float)
    direct_units: Mapped[float | None] = mapped_column(Float)
    direct_acos: Mapped[float | None] = mapped_column(Float, comment="直接ACOS%")
    direct_roas: Mapped[float | None] = mapped_column(Float)
    direct_unit_price: Mapped[float | None] = mapped_column(Float)
    indirect_sales: Mapped[float | None] = mapped_column(Float)
    indirect_orders: Mapped[float | None] = mapped_column(Float)
    indirect_units: Mapped[float | None] = mapped_column(Float)
    indirect_acos: Mapped[float | None] = mapped_column(Float, comment="间接ACOS%")
    indirect_roas: Mapped[float | None] = mapped_column(Float)
    indirect_unit_price: Mapped[float | None] = mapped_column(Float)

    # ── 品牌/站内搜索数值 ──
    branded_search: Mapped[float | None] = mapped_column(Float)
    bn_cvr: Mapped[float | None] = mapped_column(Float)
    bn_orders: Mapped[float | None] = mapped_column(Float)
    bn_sales: Mapped[float | None] = mapped_column(Float)
    bn_units: Mapped[float | None] = mapped_column(Float)
    bn_total_ad_clicks: Mapped[float | None] = mapped_column(Float)
    bn_total_ad_orders: Mapped[float | None] = mapped_column(Float)
    bn_total_ad_sales: Mapped[float | None] = mapped_column(Float)
    bn_total_ad_units: Mapped[float | None] = mapped_column(Float)

    # ── 视频 / 展示数值 ──
    complete_views: Mapped[float | None] = mapped_column(Float)
    video_5second_views: Mapped[float | None] = mapped_column(Float)
    video_5second_views_rate: Mapped[float | None] = mapped_column(Float)
    view_impressions: Mapped[float | None] = mapped_column(Float)
    cumulative_reach: Mapped[float | None] = mapped_column(Float)
    dpv: Mapped[float | None] = mapped_column(Float)
    dpv_clicks: Mapped[float | None] = mapped_column(Float)
    fist_quartile_views: Mapped[float | None] = mapped_column(Float)
    midpoint_views: Mapped[float | None] = mapped_column(Float)
    third_quartile_views: Mapped[float | None] = mapped_column(Float)
    unmutes: Mapped[float | None] = mapped_column(Float)
    vcpm: Mapped[float | None] = mapped_column(Float)
    vcpm_clicks: Mapped[float | None] = mapped_column(Float)
    vcpm_impressions: Mapped[float | None] = mapped_column(Float)
    vcpm_spends: Mapped[float | None] = mapped_column(Float)
    vctr: Mapped[float | None] = mapped_column(Float)
    vtr: Mapped[float | None] = mapped_column(Float)

    # ── 投放位数值 ──
    placement_home: Mapped[float | None] = mapped_column(Float)
    placement_product_page: Mapped[float | None] = mapped_column(Float)
    placement_rest_of_search: Mapped[float | None] = mapped_column(Float)
    placement_top: Mapped[float | None] = mapped_column(Float)
    timing_tactic_ads_type: Mapped[float | None] = mapped_column(Float)
    timing_tactic_entity_type: Mapped[float | None] = mapped_column(Float)

    # ── 百分比数值（保留百分数原值） ──
    spends_percent: Mapped[float | None] = mapped_column(Float)
    sales_percent: Mapped[float | None] = mapped_column(Float)
    orders_percent: Mapped[float | None] = mapped_column(Float)
    clicks_percent: Mapped[float | None] = mapped_column(Float)
    impressions_percent: Mapped[float | None] = mapped_column(Float)
    ad_units_percent: Mapped[float | None] = mapped_column(Float)
    view_impressions_percent: Mapped[float | None] = mapped_column(Float)
    direct_sales_percent: Mapped[float | None] = mapped_column(Float)
    direct_orders_percent: Mapped[float | None] = mapped_column(Float)
    direct_units_percent: Mapped[float | None] = mapped_column(Float)
    indirect_sales_percent: Mapped[float | None] = mapped_column(Float)
    indirect_orders_percent: Mapped[float | None] = mapped_column(Float)
    indirect_units_percent: Mapped[float | None] = mapped_column(Float)
    indirect_orders_of_orders_percent: Mapped[float | None] = mapped_column(Float)
    bn_orders_percentage: Mapped[float | None] = mapped_column(Float)
    bn_sales_percentage: Mapped[float | None] = mapped_column(Float)
    bn_units_percentage: Mapped[float | None] = mapped_column(Float)
