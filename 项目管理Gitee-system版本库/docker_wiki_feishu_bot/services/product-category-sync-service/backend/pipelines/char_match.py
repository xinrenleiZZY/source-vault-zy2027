"""字符级相似度：不依赖任何词表的模糊匹配。

用 `difflib.SequenceMatcher` 的匹配块总长，除以**类目名长度**，得到「这个类目名有多少字
按顺序出现在品名里」。

⚠️ 不能用 `SequenceMatcher.ratio()`：它的分母含品名长度，
类目名（2~6 字）对品名（20~40 字）时会被稀释到 0.1~0.2。
实测 165 条真实数据：用 `ratio()` 候选覆盖只有 11.5%，用本模块的覆盖率是 93.9%。

⚠️ 只看覆盖率也不够：`贴纸`（2 字）对 `雪花串纸质` 命中 1 个字 = 0.5，
会把 `贴纸/纸花/纸球/花环` 一起放进候选。所以命中必须同时满足
**覆盖率 ≥ floor** 且 **匹配字数 ≥ min(2, 类目名长度)**。

⚠️ 数字与单位必须先剥掉：`手环100pcs` 里的 `100pcs` 会和品名的 `50pcs27版`
匹配上 4 个字，让「手环」压过真正该中的「方形冰箱贴」。
"""

from __future__ import annotations

from difflib import SequenceMatcher

from ..utils.text_normalize import normalize, strip_quantity_version

__all__ = ["char_coverage", "char_hit", "matched_chars"]


def _clean(value: str) -> str:
    """归一化并剥掉数量/版本/包装后缀。

    Args:
        value: 原始文本。

    Returns:
        用于字符比对的文本。
    """
    return strip_quantity_version(normalize(value))


def matched_chars(name: str, text: str) -> int:
    """统计 `name` 有多少个字按顺序出现在 `text` 里（不要求连续）。

    Args:
        name: 类目名或待比对片段。
        text: 被搜索的长文本（品名 / 图片事实）。

    Returns:
        匹配到的字数。
    """
    source = _clean(name)
    target = _clean(text)
    if not source or not target:
        return 0
    matcher = SequenceMatcher(None, source, target)
    return sum(block.size for block in matcher.get_matching_blocks())


def char_coverage(name: str, text: str) -> float:
    """类目名被命中比例 = 匹配字数 ÷ 类目名字数。

    Args:
        name: 类目名。
        text: 被搜索的长文本。

    Returns:
        `[0, 1]` 的比例；空类目名返回 0。
    """
    source = _clean(name)
    if not source:
        return 0.0
    return matched_chars(source, text) / len(source)


def char_hit(
    name: str,
    text: str,
    *,
    floor: float = 0.5,
    min_chars: int = 2,
) -> tuple[float, int] | None:
    """判定一个类目名是否在文本里「算命中」。

    Args:
        name: 类目名。
        text: 被搜索的长文本。
        floor: 覆盖率下限。
        min_chars: 匹配字数下限；对短类目名自动放宽到 `len(name)`。

    Returns:
        `(覆盖率, 匹配字数)`；不达门槛返回 None。
    """
    source = _clean(name)
    if not source:
        return None
    matched = matched_chars(source, text)
    if matched < min(min_chars, len(source)):
        return None
    coverage = matched / len(source)
    if coverage < floor:
        return None
    return coverage, matched
