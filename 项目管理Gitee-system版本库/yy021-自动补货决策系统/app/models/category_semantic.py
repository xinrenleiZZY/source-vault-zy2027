"""纸质印刷类「二级分类」语义分析表（AI 判定是否属于纸灯笼类）

与 semantic_classifications（缓存天数：装饰品/非装饰品）分开建表，互不干扰：
本表只覆盖「一级分类 = 纸质印刷类」的产品，判定结果为 纸灯笼 / 非纸灯笼，
并把命中「纸灯笼」的产品写入 products.sub_category（二级分类），
从而让 resolve_lead_time 命中 category_leadtimes 的（纸质印刷类, 纸灯笼）工期。
"""

from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class CategorySemanticClassification(Base):
    __tablename__ = "category_semantic_classifications"

    asin: Mapped[str] = mapped_column(String(20), primary_key=True, comment="ASIN")
    listing_title: Mapped[str | None] = mapped_column(Text, comment="亚马逊标题(item_name)")
    level1_category: Mapped[str | None] = mapped_column(
        String(50), comment="一级分类（本分析固定为 纸质印刷类）"
    )
    semantic_level2: Mapped[str | None] = mapped_column(
        String(20), comment="二级分类语义判定：纸灯笼/非纸灯笼"
    )
    applied_sub_category: Mapped[str | None] = mapped_column(
        String(50), comment="实际写入 products.sub_category 的值（非纸灯笼为空）"
    )
    lead_time_days: Mapped[int | None] = mapped_column(
        Integer, comment="判定后该产品生效的大货工期（天），随「基础数据刷新」更新"
    )
    prompt_version: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0",
        comment="生成该行的提示词版本（版本号 +1 即自动整批重跑，见 category_semantic.PROMPT_VERSION）",
    )
    verdict_source: Mapped[str | None] = mapped_column(
        String(20), comment="判定来源：product_name=品名含灯笼的确定性规则 / ai=标题语义分析"
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.now, onupdate=datetime.now, comment="更新时间"
    )
