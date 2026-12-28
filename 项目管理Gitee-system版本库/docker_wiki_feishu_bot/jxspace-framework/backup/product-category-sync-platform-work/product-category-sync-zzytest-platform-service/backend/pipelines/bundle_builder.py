"""固定搭配核对（R8）：采购表负责提取主清单，图片负责核对与补充。

规则：
- **先取采购表的主清单**，剔除产品本体、泛化词和辅材；
- 采购表明确列出的配件直接保留；单张产品图未逐一展示，不等于配件不存在；
- 图片明确可见、采购表未列的独立实物，可标 `image_fact` 补充；
- 两边都没有的纯推断项一律丢弃；
- 视觉明确列进「无法确认」的项（图上没看到）一律剔除，**即使采购表列了**；
- 产品本体（**一级类目名**）固定放在最后；一级名本身带「套装/件套」或以「装饰」结尾时，不再重复写本体；
- 泛化词（说明书 / opp袋 / 包装袋…）与辅材（蜡线 / 回形针…）不进固定搭配。

LLM 声明的 `source` **不采信**，以本地实测为准。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from ..models import BundleItem, BundleSource
from ..utils.text_normalize import norm_key, strip_markdown_prefix
from .accessory_kind import bundle_text, category_key
from .bundle_rules import auxiliary_terms, classify, generic_terms
from .bundle_sections import unconfirmed_names, visible_accessory_names
from .ruleset import Ruleset

__all__ = [
    "BundleCheck",
    "DroppedTerm",
    "bundle_text",
    "compose_bundle",
    "product_accessories",
    "unconfirmed_names",
    "verify_bundle",
    "visible_accessory_names",
    "visible_scope",
]

# 视觉节点的输出里，只有这些段落能当「看到了」的证据（其余段落一律不算来源）。
_VISIBLE_LABELS = ("可见主体", "可见配件", "主体结构", "数量", "形状", "材质")
# 这两段写的正是「看不到 / 不是独立实物」的东西，绝不能算来源：
#   「无法确认：螺旋挂」的螺旋挂 → 没看到
#   「表面图案：雪花」→ R8 明确不算独立实物
_HIDDEN_LABELS = ("无法确认", "表面图案")


@dataclass(frozen=True)
class DroppedTerm:
    """被剔除的配件及原因（供闸门展示与人工核）。

    Attributes:
        name: 配件名。
        reason: 可读原因。
    """

    name: str
    reason: str


@dataclass(frozen=True)
class BundleCheck:
    """一次核对的结论。

    Attributes:
        items: 通过核对的配件（已定好 `source`）。
        dropped: 被剔除的项。
    """

    items: tuple[BundleItem, ...]
    dropped: tuple[DroppedTerm, ...]

    @property
    def text(self) -> str:
        """写表文本：半角 `+` 连接，顺序不敏感。"""
        return bundle_text(self.items)

    @property
    def ok(self) -> bool:
        """是否没有任何项被剔除。"""
        return not self.dropped


def visible_scope(facts: str) -> str:
    """只留「确实看到了」的段落，剔除「无法确认」与「表面图案」。

    不这么切的话，`无法确认：螺旋挂` 会被当成「图片里有螺旋挂」，
    正好把 R8 的铁律反过来用了。gate 里的独立二次确认也必须走这里。

    标签匹配前会先剥行首 Markdown 修饰（`**无法确认**：` / `- 表面图案：` /
    `1. 无法确认：`），否则模型一加粗，「没看到」就变成「看到了」。

    Args:
        facts: 视觉节点的原始事实文本（7 段格式）。

    Returns:
        可作证据的文本。
    """
    if not facts:
        return ""
    kept: list[str] = []
    for line in facts.splitlines():
        text = line.strip()
        if not text:
            continue
        probe = strip_markdown_prefix(text)
        if any(probe.startswith(label) for label in _HIDDEN_LABELS):
            continue
        kept.append(text)
    return "\n".join(kept)


def _omit_body(name: str) -> bool:
    """Whether a set or decorative category body should not repeat in G."""
    return "套装" in name or "件套" in name or name.endswith("装饰")


def product_accessories(draft: Any, image_facts: str, rules: Ruleset) -> tuple[str, ...]:
    """本产品实际有的配件：**采购表条目 + 视觉「可见配件」**，再剔无法确认/泛化/辅材。

    三处共用这一份：固定搭配门槛的「本产品配件」、冲突提示文案、
    模型没给 fixed_bundle_items 时的 G 兜底。

    Args:
        draft: 采购表草稿（提供 components）。
        image_facts: 视觉节点的原始事实文本。
        rules: 规则视图。

    Returns:
        配件名元组（去重，保持「采购表在前」的顺序）。
    """
    purchase = {norm_key(name) for name in draft.components if norm_key(name)}
    scope = visible_scope(image_facts)
    unconfirmed = unconfirmed_names(image_facts)
    generic = generic_terms(rules)
    auxiliary = auxiliary_terms(rules)
    # 纯材质描述词（白卡纸 / 牛皮纸…）不是配件：它进了清单会把固定搭配的「不足 5 项
    # 需完全一致」算歪（万圣节小礼盒曾因此变成「白卡纸+盒子 • 需 2 项」）。
    # 只用 material_words 的「纯材质」子集：木珠 / 毛球 / 扭扭棒 / 合金 等词本身
    # 就可能是独立实物配件，不能一起按材质剔掉。
    materials = {
        norm_key(str(word))
        for word in rules.classifier.get("pure_material_words", ()) or ()
        if word
    }
    out: list[str] = []
    seen: set[str] = set()
    for raw in (*draft.components, *visible_accessory_names(image_facts)):
        name = str(raw).strip()
        key = norm_key(name)
        if not key or key in seen or key in materials:
            continue
        source, _reason = classify(
            name,
            purchase=purchase,
            scope=scope,
            generic=generic,
            auxiliary=auxiliary,
            unconfirmed=unconfirmed,
        )
        if source is None:
            continue
        seen.add(key)
        out.append(name)
    return tuple(out)


def verify_bundle(
    claimed: Sequence[BundleItem],
    *,
    purchase_components: Sequence[str],
    image_facts: str,
    rules: Ruleset,
    subject: str = "",
) -> BundleCheck:
    """核对外部给出的固定搭配清单（通常是 LLM 的 `fixed_bundle_items`）。

    判定顺序：产品本体 → 泛化词 → 辅材 → 来源标记。
    `source` 一律按实测重算，不采信外部声明。

    Args:
        claimed: 待核对的配件清单。
        purchase_components: 采购对接表抽出的配件名（主清单）。
        image_facts: 视觉节点输出的原始事实文本（核对与补充证据）。
        rules: 规则视图（取泛化词 / 辅材词表）。
        subject: 产品本体名（一级类目名）；采购表条目里常有本体本身，同名项要剔除。

    Returns:
        通过项 + 剔除项。
    """
    generic = generic_terms(rules)
    auxiliary = auxiliary_terms(rules)
    purchase = {norm_key(name) for name in purchase_components if norm_key(name)}
    scope = visible_scope(image_facts)
    unconfirmed = unconfirmed_names(image_facts)
    kept: list[BundleItem] = []
    dropped: list[DroppedTerm] = []
    seen: set[str] = set()
    body_key = norm_key(subject)
    for item in claimed:
        key = norm_key(item.name)
        if not key or key in seen or key == body_key:
            continue
        seen.add(key)
        source, reason = classify(
            item.name,
            purchase=purchase,
            scope=scope,
            generic=generic,
            auxiliary=auxiliary,
            subject=subject,
            unconfirmed=unconfirmed,
        )
        if source is None:
            dropped.append(DroppedTerm(item.name, reason))
            continue
        kept.append(BundleItem(name=item.name, source=source))
    if subject and body_key and body_key not in seen and not _omit_body(subject):
        kept.append(BundleItem(name=subject, source=BundleSource.PRODUCT_BODY))
    return BundleCheck(items=tuple(kept), dropped=tuple(dropped))


def compose_bundle(
    purchase_components: Sequence[str],
    *,
    image_facts: str,
    rules: Ruleset,
    numbers: Mapping[str, str] | None = None,
    subject: str = "",
) -> BundleCheck:
    """从采购表配件自动组一版固定搭配（采购表主清单，图片核对补充）。

    用作视觉成功、但 LLM 未给 `fixed_bundle_items` 时的兜底。采购表决定
    主清单及名称，图片补充漏列项目；泛化词与辅材仍然剔除。

    Args:
        purchase_components: 采购对接表抽出的配件名。
        image_facts: 视觉节点输出的原始事实文本。
        rules: 规则视图。
        numbers: `配件名 → 数量文本`（如 `{"手环": "102条"}`），有就拼到名字前面。

    Returns:
        通过项 + 剔除项。
    """
    generic = generic_terms(rules)
    auxiliary = auxiliary_terms(rules)
    counts = {norm_key(k): v for k, v in (numbers or {}).items()}
    purchase = {norm_key(name) for name in purchase_components if norm_key(name)}
    scope = visible_scope(image_facts)
    unconfirmed = unconfirmed_names(image_facts)
    claimed: list[BundleItem] = []
    seen: set[str] = set()
    body_key = norm_key(subject)
    dropped: list[DroppedTerm] = []
    for raw in purchase_components:
        key = norm_key(raw)
        if not key or key in seen or key == body_key:
            continue
        seen.add(key)
        source, reason = classify(
            raw,
            purchase=purchase,
            scope=scope,
            generic=generic,
            auxiliary=auxiliary,
            subject=subject,
            unconfirmed=unconfirmed,
        )
        if source is None:
            dropped.append(DroppedTerm(raw, reason))
            continue
        amount = counts.get(key, "")
        name = f"{amount}{raw}" if amount else raw
        claimed.append(BundleItem(name=name, source=source))
    if subject and body_key and body_key not in seen and not _omit_body(subject):
        claimed.append(BundleItem(name=subject, source=BundleSource.PRODUCT_BODY))
    return BundleCheck(items=tuple(claimed), dropped=tuple(dropped))
