"""计划组装的三个小工具：固定搭配复核 / 命名校验 / 互斥取证文本。

从 `plan_builder` 拆出（文件超 300 行）。这里只做「给一组输入、算一个结果」，
不持有状态、不碰外部服务。
"""

from __future__ import annotations

from ..models import BundleItem, BundleSource, CategoryPath, ProductDraft
from ..utils.text_normalize import norm_key
from .bundle_builder import compose_bundle, product_accessories, verify_bundle, visible_scope
from .naming import check_naming
from .recall_layers import core_map
from .ruleset import Ruleset

__all__ = ["bundle_for", "evidence_text", "naming_bad", "naming_gate", "naming_issues"]

# 一级类目必须是单一品类词：表内 74 个一级都没有「+」，出现即视为命名违规。
_L1_COMBO_MARK = "+"
# 命名违例→「怎么改」一句话：提示模型只改名字，而不是把整条结论推翻。
# R4_CORE_NOT_TAIL 的改法要带具体名字（可照抄），由 `_r4_hint` 动态拼。
_ISSUE_HINTS = {
    "R4_CORE_MISSING": "（名称必须以直属上级类目名结尾；没有差异就留 null）",
    "R5_DIY_NOT_FIRST": "（把 DIY 挪到最前面）",
    "R5_ORDER": "（把形状词写到材质词前面）",
    "R7_NEW_COMBO_NOT_ALLOWED": "（压缩成一个单一名称；压不出来就改 need_review）",
    "R7_COMBO_WORD": "（组合类目用半角 +，且只允许复用已有的带 + 类目）",
}
# R4 残留尾巴里还能再剥掉的合法后缀（与 naming.py 的 core_tail_suffixes 对齐）。
_R4_SUFFIXES = ("套装", "件套", "装饰")


def _r4_hint(token: str, parent: str, *, allow_set: bool) -> str:
    """R4（修饰词后置）的改法：直接给出可照抄的合规名字。

    实测（国庆独立日花环套装）：模型写「花环头环手环套装」被拦后只收到
    「差异词写前面」这种抽象指令，改不对又退回错的一级。这里给两种写法。

    Args:
        token: 核心词之后多出来的残留（`NamingIssue.token`）。
        parent: 该级直属上级类目名。
        allow_set: 是否允许给「上级名+套装」（三级不给：会破坏「三级以二级全名结尾」）。

    Returns:
        拼在违规文案后面的提示文本。
    """
    prefix = str(token or "").strip()
    for suffix in _R4_SUFFIXES:
        if prefix.endswith(suffix) and len(prefix) > len(suffix):
            prefix = prefix[: -len(suffix)]
            break
    options: list[str] = []
    if prefix and parent:
        options.append(f"差异词放前面 → 「{prefix}{parent}」")
    if allow_set and parent:
        options.append(f"多件成套 → 「{parent}套装」")
    options.append("真没有差异就把该级留 null")
    return "（" + "；".join(options) + "）"


def bundle_for(
    draft: ProductDraft, result: object, rules: Ruleset
) -> tuple[BundleItem, ...]:
    """按 R8 复核固定搭配；本体用**一级类目名**，套装/装饰类不重复写。

    模型给的 `fixed_bundle_items` 为空时，用「本产品配件」（采购表 + 视觉可见）兜底组一版 ——
    否则 G 里就只剩一级名（实测母亲节贺卡：模型给空 → 写出去就是 `贺卡`）。
    模型给了但漏项时也补齐（实测花环：模型只列了挂绳 → G = `挂绳+花环`，头环、手环都丢了）。

    Args:
        draft: 采购表草稿（提供配件清单）。
        result: AI 判断结果（提供 `bundle_items`、`image_facts_text`、`level1`）。
        rules: 规则视图（取泛化词表）。

    Returns:
        复核通过、可写进 G 列的配件清单。
    """
    subject = result.level1 or ""  # type: ignore[attr-defined]
    facts = result.image_facts_text  # type: ignore[attr-defined]
    accessories = product_accessories(draft, facts, rules)
    claimed = list(result.bundle_items)  # type: ignore[attr-defined]
    if not claimed:
        return compose_bundle(
            accessories,
            image_facts=facts,
            rules=rules,
            subject=subject,
        ).items
    # 模型漏列的项用「本产品配件」补齐（source 只占位，verify 会按实测重算）。
    have = {norm_key(item.name) for item in claimed}
    claimed.extend(
        BundleItem(name=name, source=BundleSource.PURCHASE_SHEET)
        for name in accessories
        if norm_key(name) not in have
    )
    return verify_bundle(
        claimed,
        purchase_components=draft.components,
        image_facts=facts,
        rules=rules,
        subject=subject,
    ).items


def naming_issues(
    path: CategoryPath, rules: Ruleset, *, allow_plus: bool = True
) -> tuple[str, ...]:
    """二三级类目名的命名违规文本列表（空元组 = 合规）。

    核心词取**一级类目全名**（改动 26）：二级必须延着「哪一个一级」命名，
    否则同族下的二级会互相模糊（例如「天花板挂饰」下的二级不能只以「挂饰」结尾）。

    Args:
        path: 类目路径。
        rules: 规则视图。

    Returns:
        `二级「X」：…` 形式的告警文本；无违规为空元组。
    """
    out: list[str] = []
    if _L1_COMBO_MARK in (path.level1 or ""):
        out.append(f"一级「{path.level1}」：一级类目不得用 + 组合，必须是单一品类词")
    for level, name, parent in (
        ("二级", path.level2, path.level1),
        ("三级", path.level3, path.level2 or path.level1),
    ):
        if name and parent and norm_key(name) == norm_key(parent):
            out.append(
                f"{level}「{name}」：与上级「{parent}」同名，必须用形态/结构/配件/工艺差异词区分，"
                "无差异就把该级留空"
            )
    if path.level3 and path.level2 and not norm_key(path.level3).endswith(norm_key(path.level2)):
        out.append(
            f"三级「{path.level3}」：必须完整保留二级类目名「{path.level2}」在末尾，不得拆开或改序"
        )
    for level, name, parents in (
        ("二级", path.level2, (path.level1,)),
        ("三级", path.level3, (path.level2, path.level1)),
    ):
        text = norm_key(name or "")
        for parent in parents:
            head = norm_key(parent or "")
            if not text or not head or len(text) <= len(head) or not text.endswith(head):
                continue
            if head in text[: -len(head)]:
                out.append(
                    f"{level}「{name}」：特色词里又重复了上级类目名「{parent}」，"
                    "前缀只写差异词，不要再带上级名"
                )
                break
    for level, name in (("二级", path.level2), ("三级", path.level3)):
        if not name:
            continue
        parent = path.level1 if level == "二级" else (path.level2 or path.level1)
        for issue in check_naming(
            name, core_word=path.level1, rules=rules, allow_plus=allow_plus
        ):
            if issue.code == "R4_CORE_NOT_TAIL":
                hint = _r4_hint(issue.token, parent, allow_set=level == "二级")
            else:
                hint = _ISSUE_HINTS.get(issue.code, "")
            out.append(f"{level}「{name}」：{issue.message}{hint}")
    return tuple(out)


def naming_gate(
    path: CategoryPath | None, rules: Ruleset, *, proposed: bool
) -> tuple[bool, tuple[str, ...]]:
    """命名违规要不要拦：**只拦新建类目**，复用的老类目只提示。

    Args:
        path: 类目路径；None 表示没有结论。
        rules: 规则视图。
        proposed: 是否新建类目（`category_source=proposed`）。

    Returns:
        `(是否拦截, 提示文本元组)`；拦截时提示为空（因为已降级为待复核）。
    """
    messages = (
        naming_issues(path, rules, allow_plus=not proposed)
        if path is not None
        else ()
    )
    if not messages:
        return False, ()
    if proposed:
        return True, ()
    return False, tuple(f"旧类目名不合规（仅提示）：{msg}" for msg in messages)


def naming_bad(path: CategoryPath, rules: Ruleset) -> bool:
    """二三级类目名是否违反命名规范。

    Args:
        path: 类目路径。
        rules: 规则视图。

    Returns:
        有任一非空层级违规即 True。
    """
    return bool(naming_issues(path, rules))


def evidence_text(draft: ProductDraft, result: object) -> str:
    """互斥细分取证的「五处输入」拼成一段文本。

    品名 + 采购条目 + 采购内容原文 + 包装细节 + 可见配件（剔除「无法确认」「表面图案」）。

    Args:
        draft: 采购表草稿。
        result: AI 判断结果（提供视觉事实）。

    Returns:
        供子串匹配的文本。
    """
    return "\n".join(
        (
            draft.product_name,
            "、".join(draft.components),
            "\n".join(draft.content_lines),
            draft.packaging_notes,
            visible_scope(result.image_facts_text),  # type: ignore[attr-defined]
        )
    )
