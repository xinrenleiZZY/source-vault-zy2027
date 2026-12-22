"""老品季节性提前加订独立计算结果。"""

from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class OldProductAdvanceAddResult(Base):
    """按 ASIN + 开售日期保存一个销售周期的提前加订结果。

    本表不参与现有补货评分、采购触发和批次规划。利润为负时保留审计记录但
    设置 visible=False，ASIN 报告不展示提前加订栏目。每个分析日期保留一行，
    同一天重算覆盖当天结果。
    """

    __tablename__ = "old_product_advance_add_results"
    __table_args__ = (
        UniqueConstraint(
            "asin",
            "listing_date",
            "calc_date",
            name="uq_advance_add_asin_listing_calc_date",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    asin: Mapped[str] = mapped_column(
        String(20), ForeignKey("products.asin", ondelete="CASCADE"), index=True
    )
    product_name: Mapped[str | None] = mapped_column(Text)
    product_stage: Mapped[str | None] = mapped_column(String(10))
    festival_name: Mapped[str | None] = mapped_column(String(100))

    # 扫描与周期
    calc_date: Mapped[date] = mapped_column(Date, index=True, comment="最近一次评估日期")
    analysis_year: Mapped[int] = mapped_column(
        Integer, comment="上一生命周期开始日期所属年份（兼容字段）"
    )
    listing_date: Mapped[date] = mapped_column(Date, index=True, comment="预计上架开售日期")
    days_until_listing: Mapped[int] = mapped_column(Integer, comment="评估日距开售日天数")

    # 上一完整生命周期经营数据（字段名保留历史列名，避免破坏现有表结构）
    history_months: Mapped[int | None] = mapped_column(Integer, comment="周期覆盖自然月数")
    history_month_keys: Mapped[str | None] = mapped_column(Text, comment="周期覆盖自然月 JSON")
    last_year_sales: Mapped[int | None] = mapped_column(Integer, comment="上一周期总销量")
    last_year_sales_amount: Mapped[float | None] = mapped_column(Float, comment="上一周期销售额")
    last_year_gross_profit: Mapped[float | None] = mapped_column(Float, comment="上一周期毛利润")
    last_year_profit_rate: Mapped[float | None] = mapped_column(Float, comment="上一周期利润率")
    last_year_ad_spend: Mapped[float | None] = mapped_column(Float, comment="上一周期广告总花费")
    last_year_ad_sales: Mapped[float | None] = mapped_column(
        Float, comment="上一周期广告归因销售额"
    )
    last_year_acos: Mapped[float | None] = mapped_column(Float, comment="上一周期总ACOS")

    # 当前 Listing 与库存
    listing_rating: Mapped[float | None] = mapped_column(Float, comment="当前 Listing 评分")
    fba_available: Mapped[int | None] = mapped_column(Integer, comment="FBA可售")
    fba_reserved: Mapped[int | None] = mapped_column(Integer, comment="FBA预留")
    fba_fc_transfers: Mapped[int | None] = mapped_column(Integer, comment="FBA待调仓")
    local_stock: Mapped[int | None] = mapped_column(Integer, comment="本地仓库存")
    fba_inbound: Mapped[int | None] = mapped_column(Integer, comment="FBA在途")
    purchase_on_order: Mapped[int | None] = mapped_column(Integer, comment="采购待到货")
    current_inventory: Mapped[int | None] = mapped_column(
        Integer, comment="当前可用库存（与普通分析一致）"
    )
    in_transit_total: Mapped[int | None] = mapped_column(
        Integer, comment="FBA在途+采购待到货，已包含在当前可用库存"
    )

    # 数量
    box_quantity: Mapped[int | None] = mapped_column(Integer, comment="单箱数量")
    base_add_qty: Mapped[int | None] = mapped_column(Integer, comment="按上一周期销量确定的加订基数")
    first_add_qty: Mapped[int | None] = mapped_column(
        Integer, comment="首批建议加订数量；箱规缺失时为理论量"
    )
    final_add_qty: Mapped[int | None] = mapped_column(
        Integer, comment="扣除FBA+本地库存后的建议数量；缺关键数据时为空"
    )

    # 规则结论
    decision_key: Mapped[str] = mapped_column(
        String(30), index=True, comment="purchase/observe/data_missing/blocked"
    )
    decision_title: Mapped[str | None] = mapped_column(
        String(120), comment="ASIN报告栏目名称"
    )
    visible: Mapped[bool] = mapped_column(
        Boolean, default=True, index=True, comment="是否在ASIN报告展示"
    )
    data_issues: Mapped[str | None] = mapped_column(Text, comment="数据缺失与风险 JSON")
    source_details: Mapped[str | None] = mapped_column(Text, comment="计算数据来源 JSON")

    # AI 仅解释规则结论
    ai_status: Mapped[str] = mapped_column(String(20), default="none")
    ai_analysis: Mapped[str | None] = mapped_column(Text)
    ai_risks: Mapped[str | None] = mapped_column(Text)
    ai_confidence: Mapped[str | None] = mapped_column(String(10))
    ai_model: Mapped[str | None] = mapped_column(String(50))
    ai_evaluation_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("ai_evaluations.id", ondelete="SET NULL"),
        index=True,
    )
    ai_generated_at: Mapped[datetime | None] = mapped_column(DateTime)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.now, onupdate=datetime.now
    )


class OldProductAdvanceAddExclusion(Base):
    """老品提前加订排除名单。"""

    __tablename__ = "old_product_advance_add_exclusions"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    asin: Mapped[str] = mapped_column(
        String(20),
        unique=True,
        nullable=False,
        index=True,
        comment="排除分析的 ASIN",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.now,
        nullable=False,
    )
