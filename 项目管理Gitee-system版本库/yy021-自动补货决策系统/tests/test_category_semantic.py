# -*- coding: utf-8 -*-
"""纸质印刷类二级分类语义分析（AI 判定纸灯笼类 → 影响大货工期）

纯函数用例可直接跑；带库的用例标了 integration（CI 用 -m "not integration" 跳过，
需在容器内手工跑）。带库用例全程只操作自建的测试产品/测试分类，跑完清理。
"""

import asyncio

import pytest

from app.services import category_semantic as cs


# ────────────────────────── 纯函数 ──────────────────────────


@pytest.mark.parametrize("verdict,current,expected_value,expected_changed", [
    ("纸灯笼", None, "纸灯笼", True),           # 空 → 写入
    ("纸灯笼", "纸灯笼", "纸灯笼", False),       # 已是 → 不动
    ("纸灯笼", "其它二级", "纸灯笼", True),      # 覆盖为纸灯笼
    ("非纸灯笼", "纸灯笼", None, True),          # 原先误判 → 清空
    ("非纸灯笼", None, None, False),             # 本来就没有 → 不动
    ("非纸灯笼", "纸质挂饰类", "纸质挂饰类", False),  # 人工填的二级分类不动
    (None, "纸灯笼", "纸灯笼", False),            # AI 失败 → 不改动
    (None, None, None, False),
])
def test_decide_sub_category(verdict, current, expected_value, expected_changed):
    value, changed = cs.decide_sub_category(verdict, current)
    assert (value, changed) == (expected_value, expected_changed)


def test_constants_and_prompt():
    assert cs.LEVEL1 == "纸质印刷类"
    assert cs.LANTERN == "纸灯笼" and cs.NOT_LANTERN == "非纸灯笼"
    assert set(cs.VALID_LEVEL2) == {"纸灯笼", "非纸灯笼"}
    # 提示词 = 用户指定业务口径原文（2026-10-15 更新）+ 系统必需的 JSON 契约
    assert "语义定向" in cs.SYSTEM_PROMPT
    assert "禁止自行删除标题" in cs.SYSTEM_PROMPT
    assert "纸灯笼" in cs.SYSTEM_PROMPT and "非纸灯笼" in cs.SYSTEM_PROMPT
    assert "semantic_level2" in cs.SYSTEM_PROMPT
    assert cs.PROMPT_VERSION >= 2, "改提示词必须 +1 版本号，否则旧判定不会重跑"


@pytest.mark.parametrize("product_name,expected", [
    ("Renbuzhu-CL-苹果灯笼20pcs26版", True),
    ("jollylife-JO-圣诞姜饼人灯笼12个装26版", True),
    ("灯笼", True),
    ("Renbuzhu-CL-西瓜灯笼扇花套装15pcs26版", True),
    ("Renbuzhu-CL-圣诞球纸灯笼15pcs25版", True),
    # 排除词「灯笼捕光器」（2026-10-15 用户补充）：不算灯笼，退回标题语义分析
    ("Renbuzhu-CL-彩色圣诞节耶稣diy灯笼捕光器22pcs26版", False),
    ("Renbuzhu-CL-带灯彩色圣诞节耶稣diy灯笼捕光器20个26版", False),
    ("灯笼捕光器", False),
    ("Renbuzhu-CL-茶会派对装饰33pcs25版", False),   # 无灯笼字眼 → 走 AI
    ("", False),
    (None, False),
])
def test_name_rule_hit(product_name, expected):
    """品名确定性规则：品名含「灯笼」即命中（不调 AI）"""
    assert cs.name_rule_hit(product_name) is expected


def test_verdict_source_constants():
    assert cs.SOURCE_NAME_RULE == "product_name"
    assert cs.SOURCE_AI == "ai"
    assert cs.SOURCE_NAME_EXCLUDE == "product_name_exclude"
    assert cs.NAME_EXCLUDE_KEYWORDS == ("灯笼捕光器",)


@pytest.mark.parametrize("product_name,expected", [
    ("Renbuzhu-CL-彩色圣诞节耶稣diy灯笼捕光器22pcs26版", True),
    ("Renbuzhu-CL-十字架diy灯笼捕光器17pcs26版", True),
    ("灯笼捕光器", True),
    ("Renbuzhu-CL-苹果灯笼20pcs26版", False),
    ("", False),
    (None, False),
])
def test_name_exclude_hit(product_name, expected):
    """品名排除词（优先级最高）：命中即强制非纸灯笼"""
    assert cs.name_exclude_hit(product_name) is expected


def test_exclude_beats_name_rule():
    """优先级：排除词 > 品名含灯笼规则（同一条品名同时命中时以排除词为准）"""
    name = "Renbuzhu-CL-彩色圣诞节耶稣diy灯笼捕光器22pcs26版"
    assert cs.name_exclude_hit(name) is True
    assert cs.name_rule_hit(name) is False


# ────────────────────────── 带库（integration） ──────────────────────────


def _engine_and_factory():
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    from app.config import settings

    # 私有 NullPool 引擎：避免把连接绑到 asyncio.run 的临时事件循环上污染其它用例
    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    return engine, async_sessionmaker(engine, expire_on_commit=False)


@pytest.mark.integration
def test_scope_covers_paper_printing_level2_names():
    """范围 = 一级分类「纸质印刷类」下的全部领星二级分类名（含 纸灯笼 本身）"""

    async def _run():
        engine, factory = _engine_and_factory()
        try:
            async with factory() as session:
                scope = await cs.scope_level2_names(session)
                return scope
        finally:
            await engine.dispose()

    scope = asyncio.run(_run())
    assert cs.LEVEL1 in scope
    assert "纸灯笼" in scope
    assert {"纸质套装类", "纸卡/纸袋", "纸质挂饰类"} <= scope


@pytest.mark.integration
def test_lead_time_uses_lantern_row_when_sub_category_set():
    """核心效果验证：sub_category='纸灯笼' → 大货工期取（纸质印刷类, 纸灯笼）行 = 30~40 的中间值 35 天"""
    from app.models.product import Product

    async def _run():
        engine, factory = _engine_and_factory()
        try:
            async with factory() as session:
                p = Product(asin="__TEST_LANTERN__", product_name="测试-纸质灯笼",
                            category="纸质套装类", status=True, listing_title="Paper Lantern 10pcs")
                base = await _resolve(session, p, sub=None)
                lantern = await _resolve(session, p, sub="纸灯笼")
                return base, lantern
        finally:
            await engine.dispose()

    async def _resolve(session, product, sub):
        from app.services.time_axis import resolve_lead_time

        product.sub_category = sub
        return await resolve_lead_time(product, session)

    base, lantern = asyncio.run(_run())
    # 纸质套装类：15~20 → 17（未标注纸灯笼时的口径）
    assert base == 17
    # 纸灯笼：30~40 → 35（标注后改用纸灯笼工期 —— 这正是本次需求的目标）
    assert lantern == 35


@pytest.mark.integration
def test_refresh_name_rule_and_ai_path_then_cleans_up(monkeypatch):
    """编排验证（两条路径都要走对）：
      ① 品名含「灯笼」→ **不调 AI**，直接判纸灯笼（verdict_source=product_name）；
      ② 品名不含灯笼 → 走 AI 标题语义（此处用假实现，不调外部接口）；
      ③ 品名含排除词「灯笼捕光器」→ **最高优先级硬排除**：即使标题写明 Paper Lantern 也判非纸灯笼、且不调 AI。
    """
    from sqlalchemy import delete, select

    from app.models.category_semantic import CategorySemanticClassification
    from app.models.product import Product

    ASIN_BY_NAME = "__TEST_NAME_RULE__"       # 品名含灯笼 → 规则命中
    ASIN_BY_AI = "__TEST_AI_RULE__"            # 品名不含灯笼 → 走 AI
    ASIN_EXCLUDED = "__TEST_EXCLUDED__"        # 品名含「灯笼捕光器」→ 规则不命中，走 AI
    TEST_CAT = "__test_paper_printing__"
    ai_calls: list[str] = []

    async def fake_classify(asin, title):
        ai_calls.append(asin)
        # 假 AI：标题含 Paper Lantern 才算纸灯笼（用于验证排除词走的是 AI 路径、且结论可不同）
        return cs.LANTERN if "Paper Lantern" in title else cs.NOT_LANTERN

    async def fake_scope(_session):
        return {TEST_CAT}

    monkeypatch.setattr(cs, "classify_one", fake_classify)
    monkeypatch.setattr(cs, "scope_level2_names", fake_scope)

    async def _run():
        engine, factory = _engine_and_factory()
        try:
            async with factory() as session:
                for asin in (ASIN_BY_NAME, ASIN_BY_AI, ASIN_EXCLUDED):
                    await session.execute(delete(Product).where(Product.asin == asin))
                    await session.execute(delete(CategorySemanticClassification)
                                          .where(CategorySemanticClassification.asin == asin))
                session.add(Product(asin=ASIN_BY_NAME, product_name="测试-西瓜灯笼套装13pcs",
                                    category=TEST_CAT, status=True,
                                    listing_title="Watermelon Party Decorations Set"))
                session.add(Product(asin=ASIN_BY_AI, product_name="测试-纸品套装13pcs",
                                    category=TEST_CAT, status=True,
                                    listing_title="Hanging Paper Lantern 12pcs"))
                # 刻意把标题写成 Paper Lantern —— 用来验证"排除词优先级高于标题 AI 结论"
                session.add(Product(asin=ASIN_EXCLUDED, product_name="测试-耶稣diy灯笼捕光器20个",
                                    category=TEST_CAT, status=True,
                                    listing_title="Hanging Paper Lantern 12pcs"))
                await session.commit()

                stats = await cs.refresh_category_semantics(session, write=True)
                products = {
                    p.asin: p for p in (await session.execute(
                        select(Product).where(
                            Product.asin.in_([ASIN_BY_NAME, ASIN_BY_AI, ASIN_EXCLUDED])))).scalars()
                }
                rows = {
                    a: await session.get(CategorySemanticClassification, a)
                    for a in (ASIN_BY_NAME, ASIN_BY_AI, ASIN_EXCLUDED)
                }
                result = {
                    "stats": stats,
                    "name_rule_sub": products[ASIN_BY_NAME].sub_category,
                    "name_rule_source": rows[ASIN_BY_NAME].verdict_source,
                    "name_rule_lead": rows[ASIN_BY_NAME].lead_time_days,
                    "ai_sub": products[ASIN_BY_AI].sub_category,
                    "ai_source": rows[ASIN_BY_AI].verdict_source,
                    "ai_lead": rows[ASIN_BY_AI].lead_time_days,
                    "excluded_verdict": rows[ASIN_EXCLUDED].semantic_level2,
                    "excluded_sub": products[ASIN_EXCLUDED].sub_category,
                    "excluded_source": rows[ASIN_EXCLUDED].verdict_source,
                    "ai_calls": list(ai_calls),
                }
                # 清理测试数据
                for asin in (ASIN_BY_NAME, ASIN_BY_AI, ASIN_EXCLUDED):
                    await session.execute(delete(Product).where(Product.asin == asin))
                    await session.execute(delete(CategorySemanticClassification)
                                          .where(CategorySemanticClassification.asin == asin))
                await session.commit()
                return result
        finally:
            await engine.dispose()

    result = asyncio.run(_run())
    assert result["stats"]["total"] == 3
    # ① 品名规则：写回 + 来源标记 + 生效工期 35
    assert result["name_rule_sub"] == "纸灯笼"
    assert result["name_rule_source"] == "product_name"
    assert result["name_rule_lead"] == 35
    # ② AI 路径：同样写回，来源 ai
    assert result["ai_sub"] == "纸灯笼"
    assert result["ai_source"] == "ai"
    assert result["ai_lead"] == 35
    # 品名命中的那条**不该**调 AI
    assert ASIN_BY_NAME not in result["ai_calls"]
    assert ASIN_BY_AI in result["ai_calls"]
    # ③ 排除词：品名含「灯笼捕光器」→ 硬排除为非纸灯笼，**不调 AI**（标题写着 Paper Lantern 也不认）
    assert ASIN_EXCLUDED not in result["ai_calls"]
    assert result["excluded_source"] == "product_name_exclude"
    assert result["excluded_verdict"] == "非纸灯笼"
    assert result["excluded_sub"] is None
