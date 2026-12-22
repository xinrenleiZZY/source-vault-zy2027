# -*- coding: utf-8 -*-
"""listing 标签 → 节日 映射（默认种子 + 数据库覆盖 + 节日时间点表兜底）

- 默认映射写在 DEFAULT_TAG_FESTIVAL / DEFAULT_SEASON_TAGS，供首次建库种子与表为空时回退；
- 运行期优先读数据库表 tag_festival_map（scripts/sync_tag_festival_map.py 可一键同步默认值）；
- 标签还可直接命中 festival_calendar 表内的节日名（前端生命周期页新增节日后分类即时生效）。
"""

from dataclasses import dataclass, field

from sqlalchemy import select

from app.models.festival_calendar import FestivalCalendar
from app.models.tag_festival_map import TagFestivalMap

# 具体节日标签 → 系统节日名（优先匹配；默认种子）
DEFAULT_TAG_FESTIVAL = {
    "圣诞节": "圣诞节",
    "万圣节": "万圣节",
    "情人节": "情人节",
    "返校季": "返校季",
    "国庆节": "国庆节",
    "三叶草": "三叶草节",
    "毕业季": "毕业季",
    "复活节": "复活节",
    "感恩节": "感恩节",
    "基督教主题": "基督教主题",
    "狂欢节": "狂欢节",
    "fiesta": "fiesta",
    "嘉年华": "狂欢节",
    "同性恋": "同性恋月",
    "亡灵节": "亡灵节",
    "母亲节": "母亲节",
    "父亲节": "父亲节",
    "啤酒节": "啤酒节",
    "乳腺癌意识月": "乳腺癌意识月",
    "赛马节": "肯塔基赛马节",
    "六月节": "六月节",
    "谢师周": "谢师周",
    "黑人历史月": "黑人历史月",
    "超级碗": "超级碗",
    "露营主题": "露营主题",
    "西班牙裔传统月": "西班牙裔传统月",
    "调度员": "调度员感谢周",
    "家庭暴力意识月": "家庭暴力意识月",
    "儿童癌症意识": "儿童癌症意识月",
    "妇女历史月": "妇女历史月",
    "心理健康意识": "心理健康意识月",
    "牙科助理周": "牙科助理周",
    "新年": "新年",
    "糖尿病意识": "糖尿病意识月",
    "宽扎节": "宽扎节",
    "职业治疗": "职业治疗",
    "儿童虐待防治": "儿童虐待防治月",
    "阿尔茨海默症": "阿尔茨海默症",
    "降临节": "降临节",
    "美国药剂师月": "美国药剂师月",
    "癫痫意识": "癫痫意识",
    "开学第100天": "开学第100天",
    "茶会": "茶会",
}

# 季节类标签（无具体节日，仍按季节归类；默认种子）
DEFAULT_SEASON_TAGS = {
    "春季类": "春季类",
    "夏季类": "夏季类",
    "秋季类": "秋季类",
    "冬季": "冬季类",
}

# 长期产品特例标签（默认：长期、西部牛仔；可在参数表 product_type_long_tags 维护）
LONG_TAGS_DEFAULT = "长期,西部牛仔"


@dataclass
class ProductClassificationResult:
    festivals: list[str] = field(default_factory=list)
    source_tags: dict[str, list[str]] = field(default_factory=dict)
    long_term: bool = False
    product_type: str = "未分类"
    classification_status: str = "unclassified"
    error: str | None = None


async def load_festival_maps(session) -> tuple[dict, dict]:
    """从 tag_festival_map 表加载 (festival_map, season_map)；表为空时回退默认种子"""
    rows = (await session.execute(select(TagFestivalMap))).scalars().all()
    if not rows:
        return dict(DEFAULT_TAG_FESTIVAL), dict(DEFAULT_SEASON_TAGS)
    festival_map, season_map = {}, {}
    for r in rows:
        (season_map if r.category == "season" else festival_map)[r.tag] = r.festival
    return festival_map, season_map


async def load_calendar_names(session) -> set:
    """festival_calendar 表内全部节日名（前端维护，分类命中即节日产品）"""
    rows = (await session.execute(select(FestivalCalendar.festival))).scalars().all()
    return {n for n in rows if n}


async def upsert_tag_map(session, tag: str, festival: str, category: str = "festival") -> bool:
    """写入标签映射：tag 已存在时不覆盖（保留自定义映射），返回是否新增。

    生命周期页新增/编辑节日时调用，保证 tag_festival_map 与 festival_calendar 同步。
    """
    tag = (tag or "").strip()
    festival = (festival or "").strip()
    if not tag:
        return False
    row = (await session.execute(
        select(TagFestivalMap).where(TagFestivalMap.tag == tag)
    )).scalar_one_or_none()
    if row is not None:
        return False
    session.add(TagFestivalMap(tag=tag, festival=festival, category=category))
    return True


def parse_tags(tags) -> list:
    """把 tags（字符串 JSON 数组 / 逗号分隔 / 列表）规整为标签列表"""
    if not tags:
        return []
    if isinstance(tags, str):
        import json

        raw = tags.strip()
        if raw.startswith("["):
            try:
                tags = json.loads(raw)
            except (json.JSONDecodeError, TypeError):
                tags = [t.strip() for t in raw.strip("[]").split(",") if t.strip()]
        else:
            tags = [t.strip() for t in raw.split(",") if t.strip()]
    if not isinstance(tags, (list, tuple, set)):
        return []
    return [str(t).strip() for t in tags if str(t).strip()]


def festival_from_tags(tags, festival_map: dict | None = None, season_map: dict | None = None) -> str | None:
    """从 listing 标签中提取节日：先具体节日，再季节类；无匹配返回 None"""
    tags = parse_tags(tags)
    if not tags:
        return None
    festival_map = festival_map or DEFAULT_TAG_FESTIVAL
    season_map = season_map or DEFAULT_SEASON_TAGS
    for tag in tags:
        if tag in festival_map:
            return festival_map[tag]
    for tag in tags:
        if tag in season_map:
            return season_map[tag]
    return None


def classify_product(
    tags,
    long_tags: str | None = None,
    festival_tags: str | None = None,
    festival_map: dict | None = None,
    season_map: dict | None = None,
    calendar_names: set | None = None,
):
    """按 listing 标签判定 产品类型 + 节日

    兼容入口：返回 (单节日名称或 None, product_type)。
    完整规则和全部候选节日使用 classify_product_result()。
    """
    result = classify_product_result(
        tags,
        long_tags,
        festival_tags,
        festival_map,
        season_map,
        calendar_names,
    )
    festival = result.festivals[0] if len(result.festivals) == 1 else None
    return festival, result.product_type


def classify_product_result(
    tags,
    long_tags: str | None = None,
    festival_tags: str | None = None,
    festival_map: dict | None = None,
    season_map: dict | None = None,
    calendar_names: set | None = None,
) -> ProductClassificationResult:
    """解析全部候选节日和长期属性，不再按标签顺序丢弃其他节日。"""
    tag_list = parse_tags(tags)
    if not tag_list:
        return ProductClassificationResult()
    long_set = {t.strip() for t in str(long_tags or LONG_TAGS_DEFAULT).split(",") if t.strip()}
    fest_set = {t.strip() for t in str(festival_tags or "").split(",") if t.strip()}
    festival_map = festival_map or DEFAULT_TAG_FESTIVAL
    season_map = season_map or DEFAULT_SEASON_TAGS
    calendar_names = calendar_names or set()

    long_term = any(t in long_set for t in tag_list)
    ordered: list[str] = []
    sources: dict[str, list[str]] = {}

    def add(name: str | None, tag: str) -> None:
        value = str(name or "").strip()
        if not value:
            return
        if value not in sources:
            ordered.append(value)
            sources[value] = []
        if tag not in sources[value]:
            sources[value].append(tag)

    # 1) 显式节日特例标签。
    for tag in tag_list:
        if tag in fest_set:
            add(festival_map.get(tag) or tag, tag)

    # 2) 标准具体节日映射。多个不同节日全部保留。
    if not ordered:
        for tag in tag_list:
            if tag in festival_map:
                add(festival_map[tag], tag)

    # 3) 没有具体节日时，才使用季节类映射。
    if not ordered:
        for tag in tag_list:
            if tag in season_map:
                add(season_map[tag], tag)

    # 4) 标签本身就是 festival_calendar 节日名。
    if not ordered:
        for tag in tag_list:
            if tag in calendar_names:
                add(tag, tag)

    count = len(ordered)
    if count == 0:
        if long_term:
            return ProductClassificationResult(
                long_term=True,
                product_type="长期产品",
                classification_status="long_term",
            )
        return ProductClassificationResult(
            product_type="未分类",
            classification_status="unclassified",
        )
    if count == 1:
        return ProductClassificationResult(
            festivals=ordered,
            source_tags=sources,
            long_term=long_term,
            product_type="单节日+长期产品" if long_term else "节日产品",
            classification_status="single_festival_long" if long_term else "single_festival",
        )
    if long_term:
        return ProductClassificationResult(
            festivals=ordered,
            source_tags=sources,
            long_term=True,
            product_type="多节日+长期产品",
            classification_status="multi_festival_long",
        )
    return ProductClassificationResult(
        festivals=ordered,
        source_tags=sources,
        long_term=False,
        product_type="多节日分类异常",
        classification_status="multi_festival_without_long",
        error=(
            f"存在多个节日候选但没有长期产品标签，按第一个候选节日分析：{'、'.join(ordered)}"
        ),
    )
