# -*- coding: utf-8 -*-
"""新老品判定辅助

判定顺序（前两条是「特例」，命中即定论，不再看后面的条件）：
  1) 品名命中「新品判定品名特例关键词」（参数 new_product_name_keywords）→ 新品（老品 ASIN 复用场景）
  2) listing 标签命中「新品判定特例标签」（参数 product_type_new_tags，默认 26年/27年）→ 新品
  3) listing 标签命中「老品判定特例标签」（参数 product_type_old_tags）→ 老品
  4) 上架日期 list_date ≤365 天 → 新品；>365 天 → 老品
  5) list_date 缺失时用 product_stage 兜底

注意：参数值「空」= 该条规则不生效（不再回退到代码里的历史默认词），
否则用户在参数页清空了关键词却仍被判定命中。
"""

from datetime import date

# 新品判定特例标签默认值（可在参数表 product_type_new_tags 维护）
NEW_TAGS_DEFAULT = "26年,27年"

# 老品判定特例标签默认值（可在参数表 product_type_old_tags 维护）
OLD_TAGS_DEFAULT = "19年前,18年前"


def is_new_by_name_keywords(product_name, keywords: str | None) -> bool:
    """品名命中特例关键词（如 26版、27版）即视为新品"""
    if not product_name or not keywords:
        return False
    for kw in str(keywords).split(","):
        kw = kw.strip()
        if kw and kw in str(product_name):
            return True
    return False


def is_old_by_tags(tags, old_tags: str | None = None) -> bool:
    """listing 标签命中「老品判定特例标签」列表即视为老品（如 19年前、18年前）"""
    old_set = {t.strip() for t in str(old_tags if old_tags is not None else OLD_TAGS_DEFAULT).split(",") if t.strip()}
    if not old_set:
        return False
    from app.services.tag_festival import parse_tags

    return any(t in old_set for t in parse_tags(tags))


def is_new_by_tags(tags, new_tags: str | None = None) -> bool:
    """listing 标签命中「新品判定特例标签」列表即视为新品（如 26年、27年）

    精确匹配整条标签（不做包含匹配），避免「26年改进」这类标签被误判为新品。
    """
    new_set = {t.strip() for t in str(new_tags if new_tags is not None else NEW_TAGS_DEFAULT).split(",") if t.strip()}
    if not new_set:
        return False
    from app.services.tag_festival import parse_tags

    return any(t in new_set for t in parse_tags(tags))


def is_new_product_basic(
    product,
    keywords: str | None = None,
    old_tags: str | None = None,
    new_tags: str | None = None,
) -> bool:
    """同步版新老品判定：品名关键词 / 新品标签 → 老品标签 → 上架日期 → product_stage 兜底"""
    if is_new_by_name_keywords(getattr(product, "product_name", None), keywords):
        return True
    if is_new_by_tags(getattr(product, "tags", None), new_tags):
        return True
    if is_old_by_tags(getattr(product, "tags", None), old_tags):
        return False
    list_date = getattr(product, "list_date", None)
    if list_date:
        return (date.today() - list_date).days <= 365
    stage = (getattr(product, "product_stage", "") or "").strip().lower()
    if stage in ("新品", "new"):
        return True
    if stage in ("老品", "old"):
        return False
    return False


async def is_new_product(session, product) -> bool:
    """按参数表当前配置判定新老品（计算流程 / 基础数据刷新 / 脚本统一入口）

    三个参数都按「原值」使用：配置为空即该规则不生效。
    """
    from app.services.config_service import get_param

    keywords = await get_param(session, "new_product_name_keywords")
    new_tags = await get_param(session, "product_type_new_tags")
    old_tags = await get_param(session, "product_type_old_tags")
    return is_new_product_basic(product, keywords, old_tags, new_tags)
