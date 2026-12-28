"""判定结果的本地复核：找出「判错信号」，拼成一句话回给模型重判。

从 `judge_llm` 抽出来（那里快超 300 行）。只做检查、不改结论，覆盖：
语义冲突（纯X+配件 / 复用路径固定搭配对不上 / 多材质用材质词 / reason 与字段不一致 / 新建名违规）
以及闸门与本地复核的阻断项（假复用路径、配件来源标错、件数不符、缺互斥证据、
只给一级等）。
"""

from __future__ import annotations

import re
from typing import Any, Sequence

from ..models import CategoryPath, CategorySource, ClassificationPlan, Decision, ProductDraft
from ..utils.text_normalize import norm_key, normalize
from .bundle_audit import bundle_mismatch_conflict
from .gate import check_plan
from .name_evidence import duplicate_name_conflict as _duplicate_name_conflict
from .name_evidence import evidence_conflict
from .plan_assemble import bundle_for, evidence_text, naming_issues
from .plan_checks import level1_has_children, missing_mutex_evidence, set_size_mismatch
from .recall_layers import core_map
from .tier_rules import tier_conflict

__all__ = [
    "blocking_feedback",
    "bundle_mismatch_conflict",
    "conflict_detail",
    "material_naming_conflict",
    "naming_conflict",
    "qualifier_conflict",
    "reason_conflict",
    "reuse_conflict",
    "tier_conflict",
]

# 表里「纯X」表示只有主体、无配件包；复用带这个前缀的类目却有配件 → 判错。
_PURE_PREFIX = "纯"
# 采购表里写「毛毡材质」「涤纶材质」这类说法，抽出来当多材质证据。
_MATERIAL_RE = re.compile(r"([\u4e00-\u9fa5]{1,4})材质")
# reason 里点名的「新拟/新建 某级“类目”」，用来与字段对账。
_REASON_PICK_RE = re.compile(
    r"新(?:拟|建)(一级|二级|三级)[\u201c\"]([^\u201d\"]+)[\u201d\"]"
)
_MAX_BLOCKERS = 4
# 一次最多回给模型几条冲突：太多会挤占 prompt，也让模型抓不住主因。
_MAX_CONFLICTS = 3
_MAX_CONFLICT_CHARS = 800
# 命中哪类冲突→拼哪句「处理方式」（2026-12-21：从 prompt 挪到本地，按情况下发）。
_ADVICE = {
    "evidence": "一级只用品名里的主体词；二三级换证据里出现过的词",
    "qualifier": "一级都不匹配 → 按品名主体新拟一级，不要在同族一级里换着试",
    "reuse": "带「纯/无/带」的类目不复用 → 换配件相符路径或新建二三级",
    "bundle": (
        "不在同族细分里硬凑 → 按本产品配件新建二三级"
        "（差异词顺序：配件类别 > 形态 > 结构 > 工艺 > 材质；配件写类别不写具体造型；"
        "都没有就只给一级、二级留 null）"
    ),
    "material": "多材质改用形态 / 结构 / 配件差异命名",
    "reason": "按 reason 的结论重填字段，或改写 reason 与字段一致",
    "naming": (
        "只改名字：上级类目名放最后、差异词写前面；多件成套也可用「上级名+套装」；"
        "无差异就把该级留 null"
    ),
    "duplicate": "改 reused 原样复用表内那条路径",
    "tier": (
        "手环按数量分档：固定搭配条数要对上采购条数，对不上就新建「{一级}(条数-2)pcs」；"
        "品名有带单位数量（pcs/个/条…）时直接用那个数、不減"
    ),
    "blocking": "按点名的阻断项改：补二级 / 改件数 / 去掉图上没有的配件",
}


def _materials(text: str) -> tuple[str, ...]:
    """从采购内容里抽出「X材质」的材质名（去重）。"""
    return tuple(sorted({m.group(1) for m in _MATERIAL_RE.finditer(text)}))


def _accessory_names(result: Any, draft: ProductDraft) -> tuple[str, ...]:
    """本产品的配件名：采购表条目 + 模型给的 items（都剔除本体名）。

    采购表的配件条目里常常也有本体本身（如「贴纸」），不算配件——
    不过滤就会把无配件的产品当成「有配件」，误报「纯X 不可复用」。
    """
    body = {norm_key(name) for name in (result.level1, result.level2, result.level3) if name}
    names = [
        str(item)
        for item in draft.components
        if norm_key(item) and norm_key(item) not in body
    ]
    for item in result.bundle_items:
        key = norm_key(item.name)
        if key and key not in body:
            names.append(item.name)
    return tuple(dict.fromkeys(names))


def reuse_conflict(result: Any, draft: ProductDraft) -> str:
    """复用「纯X」却有配件时返回冲突说明；其余情况返回空串。"""
    if result.category_source is not CategorySource.REUSED:
        return ""
    levels = [str(n) for n in (result.level2, result.level3) if n]
    target = next((n for n in levels if n.startswith(_PURE_PREFIX)), "")
    if not target:
        return ""
    items = _accessory_names(result, draft)
    if not items:
        return ""
    return (
        f"类目「{target}」带「{_PURE_PREFIX}」前缀（只有主体、无配件包），"
        f"但本产品有配件：{'、'.join(items[:6])}；不得复用带「{_PURE_PREFIX}」的类目，"
        "请改选同族中固定方案相符的现有路径，或按规则新建合规二三级"
    )


def material_naming_conflict(result: Any, draft: ProductDraft) -> str:
    """新建二三级用了材质词、而主体与配件共现两种以上材质时返回冲突说明。"""
    if result.category_source is not CategorySource.PROPOSED:
        return ""
    names = [str(n) for n in (result.level2, result.level3) if n]
    terms = _materials("\n".join(draft.content_lines))
    if not names or len(terms) < 2:
        return ""
    hit = next((name for name in names if any(term in name for term in terms)), "")
    if not hit:
        return ""
    return (
        f"主体与配件出现 {len(terms)} 种材质（{'、'.join(terms)}），"
        f"新建类目名「{hit}」却用了材质词；多材质时不得用材质词分类或命名，"
        "请改按形态、结构或配件差异重新命名或改选现有路径"
    )


def reason_conflict(result: Any) -> str:
    """reason 里点名的「新拟/新建 某级类目」与对应字段不一致时返回冲突说明。"""
    fields = {
        "一级": ("level1_category", result.level1),
        "二级": ("level2_category", result.level2),
        "三级": ("level3_category", result.level3),
    }
    for level, name in _REASON_PICK_RE.findall(result.reason or ""):
        field, actual = fields.get(level, ("", None))
        if not actual or name == actual:
            continue
        return (
            f"reason 写的是新拟{level}「{name}」，但 {field} 填的是「{actual}」；"
            "字段与理由必须一致，请按 reason 的结论重填字段"
        )
    return ""


def naming_conflict(result: Any, rules: Any) -> str:
    """新建类目名违反命名规则（主题词、词序、一级带 + 等）时返回冲突说明。"""
    if rules is None or result.category_source is not CategorySource.PROPOSED:
        return ""
    if not result.level1:
        return ""
    path = CategoryPath(level1=result.level1, level2=result.level2, level3=result.level3)
    issues = naming_issues(path, rules, allow_plus=False)
    if not issues:
        return ""
    return (
        f"新建类目名违反命名规则：{'；'.join(issues)}；"
        "请按【类目命名】重新起名（换同族合规现有路径或改用不含违规词的合规名称）"
    )


def qualifier_conflict(
    result: Any, draft: ProductDraft, *, rules: Any, index: Any
) -> str:
    """选中的现有一级带限定词、但限定词在证据里根本没出现 → 互斥一级选错了。

    例：品名「狂欢节手推车皇冠面具装饰」选了「小汽车装饰」——同核心词「装饰」下
    限定词是互斥主体（手推车 ≠ 小汽车），模型常常认错但字段照旧。
    """
    if rules is None or index is None or not result.level1:
        return ""
    core_of, _counts = core_map(rules, index.level1_names)
    entry = core_of.get(normalize(result.level1))
    if not entry:
        return ""
    core, qualifier = entry
    if not qualifier:
        return ""
    evidence = normalize(evidence_text(draft, result))
    if qualifier in evidence:
        return ""
    return (
        f"一级「{result.level1}」的限定词「{qualifier}」在品名 / 采购内容 / 配件 / "
        f"图片事实里都没出现；同一核心词「{core}」下限定词互斥，应改用限定词相符的"
        "现有路径，或按品名限定词新拟一级"
    )


def blocking_feedback(result: Any, draft: ProductDraft, *, rules: Any, index: Any) -> str:
    """闸门 / 本地复核会拦住的阻断项（假复用、配件来源标错、件数不符、只给一级…）。"""
    if rules is None or index is None or not result.level1:
        return ""
    path = CategoryPath(level1=result.level1, level2=result.level2, level3=result.level3)
    reused = result.category_source is CategorySource.REUSED
    plan = ClassificationPlan(
        draft=draft,
        decision=Decision.REUSED if reused else Decision.PROPOSE_LOWER_LEVEL,
        category=path,
        category_source=result.category_source,
        bundle_items=bundle_for(draft, result, rules),
        image_facts_text=result.image_facts_text,
    )
    blockers = [issue.message for issue in check_plan(plan, index=index, rules=rules)]
    if path.level2 and set_size_mismatch(path.level2, draft.product_name):
        blockers.append(f"二级「{path.level2}」件数与产品名「{draft.product_name}」不一致")
    if reused:
        term = missing_mutex_evidence(path, index, evidence_text(draft, result))
        if term:
            blockers.append(f"「{term}」在品名 / 采购内容 / 包装 / 图片事实里都找不到证据")
        elif path.level2 is None and level1_has_children(path.level1, index):
            blockers.append(f"只给了一级「{path.level1}」、二级为空，但该一级下已有细分")
    if not blockers:
        return ""
    return (
        f"本地复核会拦下这一版：{'；'.join(blockers[:_MAX_BLOCKERS])}；"
        "请据此重新判定"
    )


def _level1_lock(result: Any, hits: Sequence[tuple[str, str]]) -> str:
    """只错二三级名、一级词源没被点名 → 明确说「一级已通过，不要改一级」。

    实测（国庆独立日花环套装）：第 2 次一级已经选对，模型重判时把一级又改回错的。
    """
    keys = {key for key, _text in hits}
    if not keys & {"naming", "tier", "blocking", "duplicate"} or keys & {"evidence", "qualifier"}:
        return ""
    level1 = str(getattr(result, "level1", "") or "")
    return f"一级「{level1}」已通过校验，不要改一级" if level1 else ""


def conflict_detail(
    result: Any, draft: ProductDraft, rules: Any = None, index: Any = None
) -> str:
    """本地复核汇总：按「先根因、后结果」收集冲突，最多回 3 条。

    顺序（2026-12-21）：一级词源 / 限定词互斥 → 复用与固定搭配 → 命名 / 同名 →
    闸门阻断反馈。一级选错是根因，配件对不上只是它的结果；以前 `or` 短路且固定搭配
    排在最前，模型永远看不到「一级选错了」（狂欢节手推车 → 小汽车装饰）。

    Returns:
        冲突说明（多条用「；」相连、超长截断）；无冲突返回空串。
    """
    checks = (
        ("evidence", evidence_conflict(result, draft, rules=rules)),
        ("qualifier", qualifier_conflict(result, draft, rules=rules, index=index)),
        ("tier", tier_conflict(result, draft, index=index)),
        ("reuse", reuse_conflict(result, draft)),
        ("bundle", bundle_mismatch_conflict(result, draft, rules=rules, index=index)),
        ("material", material_naming_conflict(result, draft)),
        ("reason", reason_conflict(result)),
        ("naming", naming_conflict(result, rules)),
        ("duplicate", _duplicate_name_conflict(result, rules=rules, index=index)),
        ("blocking", blocking_feedback(result, draft, rules=rules, index=index)),
    )
    hits = [(key, text) for key, text in checks if text]
    if not hits:
        return ""
    body = "；".join(text for _key, text in hits[:_MAX_CONFLICTS])
    advice: list[str] = []
    for key, _text in hits[:_MAX_CONFLICTS]:
        line = _ADVICE.get(key)
        if line and line not in advice:
            advice.append(line)
    lock = _level1_lock(result, hits)
    if lock:
        advice.append(lock)
    if advice:
        body += "。处理方式：" + "；".join(advice)
    return body[:_MAX_CONFLICT_CHARS]
