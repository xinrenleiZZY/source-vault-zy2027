# -*- coding: utf-8 -*-
"""纸质印刷类「二级分类」语义分析：AI 判定是否属于纸灯笼类

与缓存天数语义分类（装饰品/非装饰品，见 semantic_classify.py）同套路：
DeepSeek 读亚马逊标题 → 结果落库 → 随「基础数据刷新」更新 → 页面仅展示。

差异与口径（2026-10-15 用户需求）：
  · 只针对**一级分类 = 纸质印刷类**的产品。products.category 存的是领星二级分类名
    （如 纸质套装类/纸卡/纸袋/纸质挂饰类…），一级分类由 category_leadtimes 的
    level1↔level2 映射反查得到；
  · 判定结果为「纸灯笼 / 非纸灯笼」；
  · 判为纸灯笼的产品写入 products.sub_category='纸灯笼'（二级分类），于是
    resolve_lead_time 命中 category_leadtimes 的（纸质印刷类, 纸灯笼）行
    —— 现网该行为 30~40 天（取中间值 35 天），替代原先按领星二级分类算出的工期
    （如 纸质套装类 = 15~20 → 17 天），后续所有分析（触发判断/建议量/评分/到货日）随之用新工期。
  · 只改动本分析自己写入的值：sub_category 若是人工填的其它二级分类，不会被清掉。
"""

import asyncio
import json
import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.category_leadtime import CategoryLeadtime
from app.models.category_semantic import CategorySemanticClassification
from app.models.product import Product
from app.services.ai_eval import _parse_json_text, ai_enabled, chat_completion

logger = logging.getLogger(__name__)

LEVEL1 = "纸质印刷类"
LANTERN = "纸灯笼"
NOT_LANTERN = "非纸灯笼"
VALID_LEVEL2 = (LANTERN, NOT_LANTERN)

# 由本分析负责写入/清理的 products.sub_category 取值（其它值视为人工维护，不碰）
MANAGED_SUB_CATEGORIES = {LANTERN}

# 提示词版本：**每次修改提示词都必须 +1** —— 版本号落库后，旧版本记录会被视为待分析，
# 下一次「基础数据刷新」自动整批重跑（无需手工清库、也不会因为标题没变而跳过）。
PROMPT_VERSION = 2

SYSTEM_PROMPT = (
    # ── 用户指定口径（2026-10-15 20:xx 更新的业务原文，勿自行改写）──
    "请给以下标题做语义定向，找出纸制灯笼的产品，并把是纸制灯笼的所有标题输出给我。"
    "注意：如果不同标题之间存在语义重复，需要保留标题，禁止自行删除标题。"
    # ── 系统固定格式要求（逐条落库/可追溯必需，语义词与输出契约）──
    "semantic_level2 可填范围：纸灯笼/非纸灯笼"
    "（标题属于纸制灯笼（paper lantern）产品填「纸灯笼」，否则填「非纸灯笼」）。"
    '固定输入格式{"asin":"XXX","listing_title":"XXX"}，'
    '固定输出格式{"asin":"XXX","listing_title":"XXX","semantic_level2":"纸灯笼/非纸灯笼"}。'
    "只返回标准 JSON，不要输出任何其他内容。"
)


# 判定来源：品名确定性规则 / 标题语义分析
SOURCE_NAME_RULE = "product_name"
SOURCE_AI = "ai"
SOURCE_NAME_EXCLUDE = "product_name_exclude"

# 品名确定性规则：**范围内（一级分类=纸质印刷类）产品，品名含「灯笼」即判为纸灯笼**
# （2026-10-15 用户补充口径："在纸制品类目，含'灯笼'字眼的品名，都是灯笼"）
NAME_KEYWORD = "灯笼"

# 品名**排除词（优先级最高）**：命中即强制判「非纸灯笼」——不走品名规则、也不看标题 AI 结论。
# 2026-10-15 用户补充：排除「灯笼捕光器」（灯笼造型的捕光手工/剪影 DIY，属纸品但不属纸灯笼）
NAME_EXCLUDE_KEYWORDS = ("灯笼捕光器",)


def name_exclude_hit(product_name: str | None) -> bool:
    """品名排除词（最高优先级）：命中即强制非纸灯笼"""
    name = product_name or ""
    return any(kw in name for kw in NAME_EXCLUDE_KEYWORDS)


def name_rule_hit(product_name: str | None) -> bool:
    """品名确定性规则：品名含「灯笼」且未命中排除词即命中（不调 AI）"""
    name = product_name or ""
    if NAME_KEYWORD not in name:
        return False
    return not name_exclude_hit(name)


def decide_sub_category(semantic_level2: str | None, current: str | None) -> tuple[str | None, bool]:
    """AI 判定 + 当前 sub_category → (应写入 products.sub_category 的值, 是否需要改动)

    · 判定「纸灯笼」→ 写 '纸灯笼'；
    · 判定「非纸灯笼」→ 仅当现值是本分析写入的 '纸灯笼' 时清空，人工填的其它二级分类保持不动；
    · 判定无效（None，AI 失败/非法值）→ 不改动。
    """
    cur = (current or "").strip()
    if semantic_level2 == LANTERN:
        return LANTERN, cur != LANTERN
    if semantic_level2 == NOT_LANTERN:
        if cur in MANAGED_SUB_CATEGORIES:
            return None, True
        return (cur or None), False
    return (cur or None), False


async def scope_level2_names(session: AsyncSession) -> set[str]:
    """「一级分类 = 纸质印刷类」在 products.category 上的取值集合（领星二级分类名）+ 一级名本身"""
    rows = (await session.execute(
        select(CategoryLeadtime.level2_category).where(CategoryLeadtime.level1_category == LEVEL1)
    )).scalars().all()
    return {str(r).strip() for r in rows if r and str(r).strip()} | {LEVEL1}


async def classify_one(asin: str, listing_title: str) -> str | None:
    """调用 AI 判定单个标题是否纸灯笼类，返回「纸灯笼」/「非纸灯笼」，非法或失败返回 None"""
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": json.dumps({"asin": asin, "listing_title": listing_title}, ensure_ascii=False),
        },
    ]
    # 与缓存天数语义分类同样给足输出预算（推理模型 reasoning_tokens 会吃预算）
    text = await chat_completion(messages, temperature=0.0, max_tokens=393216, json_mode=True)
    data = _parse_json_text(text)
    value = (data.get("semantic_level2") or "").strip()
    if value not in VALID_LEVEL2:
        logger.warning("ASIN %s 二级分类语义返回值非法: %s", asin, value)
        return None
    return value


async def get_level2_semantic(session: AsyncSession, asin: str) -> str | None:
    """读取某 ASIN 的二级分类语义判定（无记录返回 None）"""
    if not asin:
        return None
    row = await session.get(CategorySemanticClassification, asin)
    return row.semantic_level2 if row else None


async def refresh_category_semantics(
    session: AsyncSession, write: bool = True, limit: int | None = None, concurrency: int = 8,
    force: bool = False, asins: list[str] | None = None,
) -> dict:
    """刷新「纸质印刷类」产品的二级分类语义。返回统计。

    判定优先级（2026-10-15 起，从上到下）：
      ① **品名排除词（最高优先级）**：品名含「灯笼捕光器」→ 强制非纸灯笼，不看标题 AI 结论
         （verdict_source=product_name_exclude）；
      ② **品名规则（确定性，不调 AI）**：品名含「灯笼」→ 纸灯笼（verdict_source=product_name）；
      ③ 标题语义分析（DeepSeek）：标题未变化且提示词版本一致时复用缓存（verdict_source=ai）。

    force=True：忽略缓存，AI 口径整批重跑（改了提示词又没升 PROMPT_VERSION 时的兜底手段）。
    """
    from app.services.time_axis import resolve_lead_time

    if not ai_enabled():
        logger.info("二级分类语义分析跳过：AI 未启用")
        return {"total": 0, "classified": 0, "unchanged": 0, "failed": 0,
                "lantern": 0, "sub_category_updated": 0, "skipped": "ai_disabled"}

    scope = await scope_level2_names(session)
    query = (
        select(Product)
        .where(Product.status == True, Product.category.in_(scope))  # noqa: E712
        .order_by(Product.asin)
    )
    if asins:
        query = query.where(Product.asin.in_(asins))
    products = (await session.execute(query)).scalars().all()
    if limit:
        products = products[:limit]

    existing = {
        r.asin: r
        for r in (await session.execute(select(CategorySemanticClassification))).scalars().all()
    }

    pending: list[tuple[str, str]] = []      # 需要走 AI 判定的（标题+提示词版本有变化）
    rule_hits: list[Product] = []            # 品名规则命中：直接判纸灯笼，不调 AI
    excluded: list[Product] = []             # 品名排除词命中：强制非纸灯笼，不调 AI
    unchanged = 0
    for p in products:
        row = existing.get(p.asin)
        if name_exclude_hit(p.product_name):
            # 排除词优先级最高：如「…diy灯笼捕光器20个」这类纸品，标题里写着 Paper Lantern 也不算纸灯笼
            if (not force and row is not None and row.semantic_level2 == NOT_LANTERN
                    and row.verdict_source == SOURCE_NAME_EXCLUDE):
                unchanged += 1
            else:
                excluded.append(p)
            continue
        if name_rule_hit(p.product_name):
            # 品名含「灯笼」→ 纸灯笼（确定性规则优先，且不消耗 AI 额度）
            if (not force and row is not None and row.semantic_level2 == LANTERN
                    and row.verdict_source == SOURCE_NAME_RULE):
                unchanged += 1
            else:
                rule_hits.append(p)
            continue
        title = p.listing_title or ""
        # 注意：只有「AI 判定」来源的行才算命中 AI 缓存 —— 品名规则写过的行（verdict_source=
        # product_name）一旦不再命中规则（如新增排除词），必须回到 AI 路径重新判定，
        # 否则会拿着"品名规则"的结论当成 AI 结论继续沿用。
        if (not force and row and row.prompt_version == PROMPT_VERSION
                and row.listing_title == title and row.semantic_level2 in VALID_LEVEL2
                and row.verdict_source == SOURCE_AI):
            unchanged += 1
        else:
            pending.append((p.asin, title))

    sem = asyncio.Semaphore(max(1, concurrency))

    async def _worker(asin: str, title: str) -> tuple[str, str, str | None]:
        async with sem:
            try:
                return asin, title, await classify_one(asin, title)
            except Exception as e:  # noqa: BLE001
                logger.error("ASIN %s 二级分类语义分析失败: %s", asin, e)
                return asin, title, None

    results = await asyncio.gather(*(_worker(a, t) for a, t in pending))

    pmap = {p.asin: p for p in products}
    pending_asins = {a for a, _t in pending}
    classified = failed = lantern = sub_updated = 0
    for asin, title, value in results:
        if value is None:
            failed += 1
            continue
        classified += 1
        lantern += 1 if value == LANTERN else 0

        product = pmap.get(asin)
        new_sub, changed = decide_sub_category(value, product.sub_category if product else None)
        if write and product is not None and changed:
            product.sub_category = new_sub
            sub_updated += 1

        if write:
            row = existing.get(asin)
            if row is None:
                row = CategorySemanticClassification(asin=asin)
                session.add(row)
                existing[asin] = row
            row.listing_title = title
            row.level1_category = LEVEL1
            row.semantic_level2 = value
            row.applied_sub_category = new_sub
            row.prompt_version = PROMPT_VERSION
            row.verdict_source = SOURCE_AI
            # 生效工期：改的是 sub_category，必须让对象属性先生效再解析
            row.lead_time_days = (
                await resolve_lead_time(product, session) if product is not None else None
            )

    # ── 品名规则命中：直接判纸灯笼（不调 AI）──
    rule_applied = 0
    for p in rule_hits:
        if write:
            row = existing.get(p.asin)
            if row is None:
                row = CategorySemanticClassification(asin=p.asin)
                session.add(row)
                existing[p.asin] = row
            row.listing_title = p.listing_title
            row.level1_category = LEVEL1
            row.semantic_level2 = LANTERN
            row.applied_sub_category = LANTERN
            row.verdict_source = SOURCE_NAME_RULE
        new_sub, changed = decide_sub_category(LANTERN, p.sub_category)
        if write and changed:
            p.sub_category = new_sub
            sub_updated += 1
        if write:
            row.lead_time_days = await resolve_lead_time(p, session)
        lantern += 1
        classified += 1
        rule_applied += 1

    # ── 品名排除词命中：强制非纸灯笼（最高优先级，不调 AI）──
    excluded_applied = 0
    for p in excluded:
        new_sub, changed = decide_sub_category(NOT_LANTERN, p.sub_category)
        if write and changed:
            p.sub_category = new_sub
            sub_updated += 1
        if write:
            row = existing.get(p.asin)
            if row is None:
                row = CategorySemanticClassification(asin=p.asin)
                session.add(row)
                existing[p.asin] = row
            row.listing_title = p.listing_title
            row.level1_category = LEVEL1
            row.semantic_level2 = NOT_LANTERN
            row.applied_sub_category = new_sub
            row.verdict_source = SOURCE_NAME_EXCLUDE
            row.prompt_version = PROMPT_VERSION
            row.lead_time_days = await resolve_lead_time(p, session)
        classified += 1
        excluded_applied += 1

    # 未变化的产品也要自愈：判定为纸灯笼、但 products.sub_category 被清掉或被同步覆盖时补回，
    # 保证「随基础数据刷新更新」的效果不会因为别处改动而丢失（不需要再调 AI）。
    if write:
        for asin, row in existing.items():
            if asin in pending_asins or row.semantic_level2 != LANTERN:
                continue
            product = pmap.get(asin)
            if product is None or (product.sub_category or "").strip() == LANTERN:
                continue
            product.sub_category = LANTERN
            row.applied_sub_category = LANTERN
            row.lead_time_days = await resolve_lead_time(product, session)
            sub_updated += 1

    if write:
        await session.commit()
    logger.info(
        "二级分类语义分析完成: 范围内=%s classified=%s unchanged=%s failed=%s 纸灯笼=%s 写回sub_category=%s "
        "品名规则命中=%s 品名排除词命中=%s",
        len(products), classified, unchanged, failed, lantern, sub_updated, rule_applied, excluded_applied,
    )
    return {
        "total": len(products),
        "classified": classified,
        "unchanged": unchanged,
        "failed": failed,
        "lantern": lantern,
        "sub_category_updated": sub_updated,
        "name_rule_applied": rule_applied,
        "name_exclude_applied": excluded_applied,
        "scope_level2": sorted(scope),
    }
