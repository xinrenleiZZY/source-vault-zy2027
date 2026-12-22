"""方案大厅：自定义分析方案与按日分析报告。"""

from datetime import date, datetime

from sqlalchemy import BigInteger, Boolean, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class AnalysisPlan(Base):
    __tablename__ = "analysis_plans"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, index=True, comment="方案名称")

    # 选择模式：all=全选；single=单选；multiple=多选。值为 JSON 数组文本。
    product_level_mode: Mapped[str] = mapped_column(String(12), default="all", comment="产品等级选择模式")
    product_levels_json: Mapped[str | None] = mapped_column(Text, comment="产品等级 JSON")
    life_cycle_mode: Mapped[str] = mapped_column(String(12), default="all", comment="生命周期选择模式")
    life_cycles_json: Mapped[str | None] = mapped_column(Text, comment="生命周期 JSON")
    operator_mode: Mapped[str] = mapped_column(String(12), default="all", comment="负责人选择模式")
    operators_json: Mapped[str | None] = mapped_column(Text, comment="负责人 JSON")
    category_mode: Mapped[str] = mapped_column(String(12), default="all", comment="分类选择模式")
    categories_json: Mapped[str | None] = mapped_column(Text, comment="分类 JSON")
    asin_mode: Mapped[str] = mapped_column(String(12), default="all", comment="ASIN选择模式")
    asins_json: Mapped[str | None] = mapped_column(Text, comment="ASIN JSON")

    with_daily_report: Mapped[bool] = mapped_column(Boolean, default=True, comment="是否生成并推送日报")
    with_board_image: Mapped[bool] = mapped_column(Boolean, default=False, comment="是否附带推送方案大屏大图")

    created_by: Mapped[str | None] = mapped_column(String(100), comment="创建人")
    updated_by: Mapped[str | None] = mapped_column(String(100), comment="最后编辑人")
    last_analyzed_at: Mapped[datetime | None] = mapped_column(DateTime, comment="最后分析时间")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, comment="创建时间")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.now, onupdate=datetime.now, comment="更新时间"
    )


class AnalysisPlanReport(Base):
    __tablename__ = "analysis_plan_reports"
    __table_args__ = (
        UniqueConstraint("plan_id", "analysis_date", name="uq_analysis_plan_report_date"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    plan_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("analysis_plans.id", ondelete="CASCADE"), index=True, comment="方案ID"
    )
    analysis_date: Mapped[date] = mapped_column(Date, index=True, comment="分析日期")
    data_date: Mapped[date | None] = mapped_column(Date, comment="结果数据日期")

    total_asins: Mapped[int] = mapped_column(Integer, default=0, comment="方案 ASIN 总数")
    result_count: Mapped[int] = mapped_column(Integer, default=0, comment="有分析结果数")
    immediate_count: Mapped[int] = mapped_column(Integer, default=0, comment="立即采购数")
    observe_count: Mapped[int] = mapped_column(Integer, default=0, comment="观察数")
    pause_count: Mapped[int] = mapped_column(Integer, default=0, comment="暂停数")
    stockout_count: Mapped[int] = mapped_column(Integer, default=0, comment="断货风险数")
    overstock_count: Mapped[int] = mapped_column(Integer, default=0, comment="库存积压数")
    success_count: Mapped[int] = mapped_column(Integer, default=0, comment="计算成功数")
    failed_count: Mapped[int] = mapped_column(Integer, default=0, comment="计算失败数")

    summary_json: Mapped[str | None] = mapped_column(Text, comment="完整分析结果快照")
    ai_summary: Mapped[str | None] = mapped_column(Text, comment="AI 总结")
    adopted: Mapped[bool] = mapped_column(Boolean, default=False, comment="报告是否采纳")
    adopted_at: Mapped[datetime | None] = mapped_column(DateTime, comment="采纳时间")
    adopted_by: Mapped[str | None] = mapped_column(String(100), comment="采纳人")
    adoption_note: Mapped[str | None] = mapped_column(Text, comment="采纳备注")
    source_job_id: Mapped[str | None] = mapped_column(String(32), comment="来源任务ID")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, comment="创建时间")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.now, onupdate=datetime.now, comment="更新时间"
    )
