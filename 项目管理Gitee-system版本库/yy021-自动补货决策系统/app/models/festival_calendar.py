"""节日日历表 - 按节日系列和周期年份存储日期、热卖期、上架开卖时间。"""

import uuid
from datetime import date, datetime

from sqlalchemy import Boolean, DateTime, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class FestivalCalendar(Base):
    __tablename__ = "festival_calendar"
    __table_args__ = (
        UniqueConstraint("series_key", "festival_year", name="uq_festival_series_year"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    series_key: Mapped[str] = mapped_column(
        String(64),
        index=True,
        default=lambda: uuid.uuid4().hex,
        comment="同一节日跨年度记录的稳定系列标识",
    )
    festival_year: Mapped[int] = mapped_column(
        Integer,
        index=True,
        default=lambda: date.today().year,
        comment="节日周期年份；跨年节日的具体日期可落在下一年",
    )
    is_manual: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        comment="是否人工编辑过；自动年度同步不覆盖人工记录",
    )
    festival: Mapped[str] = mapped_column(String(100), index=True, comment="节日名称")
    festival_en: Mapped[str | None] = mapped_column(String(100), comment="节日英文名")
    listing_start: Mapped[datetime | None] = mapped_column(DateTime, comment="亚马逊预计上架开卖时间")
    festival_date: Mapped[datetime | None] = mapped_column(DateTime, comment="节日/主题时间")
    festival_end: Mapped[datetime | None] = mapped_column(DateTime, comment="预设节日/主题结束时间")
    festival_periods: Mapped[str | None] = mapped_column(Text, comment="节日/主题时间段JSON：[{start,end,label}]，支持一个或多个时间段")
    hot_period: Mapped[str | None] = mapped_column(String(50), comment="热卖期（如 11-12月）")
    hot_start_month: Mapped[int | None] = mapped_column(Integer, comment="热卖开始月份")
    hot_end_month: Mapped[int | None] = mapped_column(Integer, comment="热卖结束月份")
    launch_stage: Mapped[str | None] = mapped_column(String(100), comment="启动期（月份区间）")
    growth_stage: Mapped[str | None] = mapped_column(String(100), comment="增长期（月份区间）")
    mature_stage: Mapped[str | None] = mapped_column(String(100), comment="成熟期（月份区间）")
    decline_stage: Mapped[str | None] = mapped_column(String(100), comment="下降期（月份区间）")
    notes: Mapped[str | None] = mapped_column(Text, comment="备注")
    festival_kind: Mapped[str | None] = mapped_column(
        String(20), comment="节日类型：季节类=整季销售（冬季类/夏季类等）；空=普通节日"
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, comment="创建时间")
