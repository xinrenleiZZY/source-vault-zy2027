"""文本归一化纯函数（召回与去重共用）。

只做字符串处理：不读文件、不查规则表，主题词/颜色词等词表一律由调用方传入，
因此可以完全离线单测。
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Iterable, Sequence

__all__ = [
    "as_flag",
    "canonical_product_name",
    "cell_text",
    "contains_any",
    "norm_key",
    "normalize",
    "strip_brand_site",
    "strip_markdown_prefix",
    "strip_quantity_version",
    "strip_words",
    "to_halfwidth",
]

# 零宽字符与双向控制符：肉眼不可见，但会让相等判断失败。
_INVISIBLE_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\ufeff]")
# 连续空白（含全角空格被 NFKC 转换后的普通空格）。
_SPACE_RE = re.compile(r"\s+")
# 品牌/站点分隔符：只用连字符族和下划线，避免误切产品名里的斜杠。
_SEGMENT_RE = re.compile(r"[-\u2010-\u2015_]+")
# 纯 ASCII 段视为品牌或站点码（如 `Maqiauly` / `ND`）。
_ASCII_TAG_RE = re.compile(r"[A-Za-z0-9]+")
# 单段品牌/站点码最长长度，超过就不当标记处理。
_TAG_MAX_LEN = 12
# 数量装数：`29个装` / `2pcs` / `10 pack`；**只认词尾**，避免 `17个装灯笼` 被删成 `灯笼`。
_PACK_TAIL_RE = re.compile(
    r"(?:\s*\d+\s*(?:个|只|支|件|枚|片|张|条|套|箱)?\s*(?:装|pcs\.?|pc|pack|packs|set|sets))\s*$",
    re.IGNORECASE,
)
# 版本号：`26版` / `3代`；同样只认词尾。
_VERSION_TAIL_RE = re.compile(r"(?:\s*\d+\s*(?:版|代))\s*$")

# 「是否带灯 / 是否带笔」这类列的真实取值：实测只出现过 `/`、`\`、空、`否`。
_TRUE_FLAGS = frozenset({"是", "有", "带", "需要", "要", "y", "yes", "1", "true", "√", "✓", "v"})


def cell_text(value: Any) -> str:
    """把单元格值转成去首尾空白的字符串。

    Args:
        value: 任意单元格值（`None` / 数字 / 字符串）。

    Returns:
        去空白的字符串；`None` 返回空串。
    """
    return "" if value is None else str(value).strip()


def as_flag(value: Any) -> bool:
    r"""把「是 / 否」类单元格归一成布尔。

    Args:
        value: 单元格原始值。

    Returns:
        是否确实为真；`/`、`\`、`否`、空、`-`、`0` 一律为假。
    """
    return cell_text(value).casefold() in _TRUE_FLAGS
# 尾缀剥除轮次上限：`…29个装26版` 需要两轮。
_MAX_STRIP_ROUNDS = 4
_TAIL_PATTERNS: tuple[re.Pattern[str], ...] = (_VERSION_TAIL_RE, _PACK_TAIL_RE)

# 行首 Markdown 修饰：`**` / `*` / `_` / `-` / `>` / `#` / `1.` / `1)` / `•`
_MD_PREFIX_RE = re.compile(r"^(?:[#*_>+•\-]+\s*|\d{1,2}[.)]\s*)+")


def strip_markdown_prefix(text: str) -> str:
    """剥掉行首的 Markdown 修饰符，便于按裸标签做前缀匹配。

    模型（尤其 Gemini）常输出 `**无法确认**：蝴蝶`。若不做这一步，
    `startswith("无法确认")` 会失效 —— 「没看到」被当成「看到了」，
    正好把 R8 铁律反着用；同理「表面图案」里的印刷元素会变成独立实物。

    Args:
        text: 单行文本。

    Returns:
        去掉行首 `**` / `*` / `-` / `1.` / `>` / `#` 等修饰后的文本。
    """
    return _MD_PREFIX_RE.sub("", (text or "").strip()).strip()
# 噪声词最短长度：单字（如颜色词 `红`）会切碎 `红色`/`红薯`，一律不参与剔除。
_MIN_NOISE_WORD_LEN = 2
# 归一化 key 只保留中文、字母与数字。
_KEY_KEEP_RE = re.compile(r"[^0-9a-z\u4e00-\u9fff]+")


def to_halfwidth(text: str) -> str:
    """把全角字符转成半角（NFKC）。

    Args:
        text: 原始文本。

    Returns:
        半角化后的文本；输入为空时返回空串。
    """
    if not text:
        return ""
    return unicodedata.normalize("NFKC", text)


def normalize(text: str) -> str:
    """通用归一化：半角化 → 去不可见字符 → 空白折叠 → 去首尾空白 → 小写。

    Args:
        text: 原始文本。

    Returns:
        归一化后的文本；输入为空时返回空串。
    """
    if not text:
        return ""
    half = to_halfwidth(text)
    cleaned = _INVISIBLE_RE.sub("", half)
    collapsed = _SPACE_RE.sub(" ", cleaned).strip()
    return collapsed.casefold()


def norm_key(text: str) -> str:
    """生成用于相等比较/同义词比对的紧凑 key。

    只保留中文、字母与数字，其余字符（空格、标点、括号）全部丢弃。

    Args:
        text: 原始文本。

    Returns:
        紧凑 key；输入为空时返回空串。
    """
    return _KEY_KEEP_RE.sub("", normalize(text))


def contains_any(haystack: str, needles: Iterable[str]) -> bool:
    """判断 `haystack` 是否包含 `needles` 中任一个非空词。

    两侧都先归一化，因此全角/大小写差异不影响判断。

    Args:
        haystack: 被搜索的文本。
        needles: 候选词集合。

    Returns:
        命中任一非空词返回 True。
    """
    target = normalize(haystack)
    if not target:
        return False
    for needle in needles:
        word = normalize(needle)
        if word and word in target:
            return True
    return False


def strip_words(text: str, words: Sequence[str]) -> str:
    """从文本中剔除给定词（长词优先，避免短词把长词切碎）。

    长度小于 2 的词会被忽略：单字颜色/主题词会切碎正常词组
    （`红` 会把 `红色` 剔成 `色`），词表应写完整词形。

    Args:
        text: 原始文本。
        words: 待剔除词，如主题词、颜色词。

    Returns:
        剔除后的归一化文本。
    """
    result = normalize(text)
    if not result:
        return ""
    candidates = {normalize(word) for word in words if normalize(word)}
    targets = sorted(
        (word for word in candidates if len(word) >= _MIN_NOISE_WORD_LEN),
        key=len,
        reverse=True,
    )
    for word in targets:
        if word in result:
            result = result.replace(word, "")
    return normalize(result)


def strip_brand_site(name: str) -> str:
    """剥掉产品名开头的品牌与站点码。

    形如 `Maqiauly-ND-红色圣诞节胡桃夹子车库磁贴29个装` 会得到
    `红色圣诞节胡桃夹子车库磁贴29个装`。只有「开头连续若干段为纯 ASCII 短码」
    且剥离后仍剩余至少一段时才生效，否则原样返回。

    Args:
        name: 原始产品名。

    Returns:
        去掉品牌/站点后的文本。
    """
    text = normalize(name)
    if not text:
        return ""
    segments = [segment.strip() for segment in _SEGMENT_RE.split(text) if segment.strip()]
    if len(segments) < 2:
        return text
    keep_from = 0
    for index, segment in enumerate(segments[:-1]):
        is_tag = bool(_ASCII_TAG_RE.fullmatch(segment)) and len(segment) <= _TAG_MAX_LEN
        if not is_tag:
            break
        keep_from = index + 1
    if keep_from == 0:
        return text
    return "-".join(segments[keep_from:])


def strip_quantity_version(name: str) -> str:
    """剔除**词尾**的数量装数与版本号，如 `29个装`、`26版`、`2pcs`。

    只从尾部反复剥，不碰中间：`17个装灯笼` 与 `9个装灯笼` 按 Q8 口径属于
    不同类目，数量在词中时必须保留。

    Args:
        name: 原始产品名。

    Returns:
        剔除后的归一化文本。
    """
    text = normalize(name)
    if not text:
        return ""
    for _ in range(_MAX_STRIP_ROUNDS):
        before = text
        for pattern in _TAIL_PATTERNS:
            text = normalize(pattern.sub("", text))
        if text == before:
            break
    return text


def canonical_product_name(name: str, *, noise_words: Sequence[str] = ()) -> str:
    """把产品名压成用于召回比对的规范形式。

    依次执行：剥品牌/站点 → 剔主题与颜色等噪声词 → 剔数量与版本 → 归一化。

    Args:
        name: 原始产品名。
        noise_words: 噪声词表（主题词、颜色词等）。

    Returns:
        规范形式；输入为空时返回空串。
    """
    text = strip_brand_site(name)
    if noise_words:
        text = strip_words(text, noise_words)
    return strip_quantity_version(text)
