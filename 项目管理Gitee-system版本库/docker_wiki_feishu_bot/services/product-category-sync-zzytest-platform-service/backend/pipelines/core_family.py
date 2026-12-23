"""核心词族映射：实时一级类目 → (core_word, qualifier) + 成员数。

从 `recall_layers` 拆出，只为让单文件不超 300 行；调用方仍走 `recall_layers.core_map`。
"""

from __future__ import annotations

from typing import Sequence

from ..utils.text_normalize import normalize
from .ruleset import Ruleset

__all__ = ["core_map"]


def core_map(
    rules: Ruleset, level1_names: Sequence[str] | None = None
) -> tuple[dict[str, tuple[str, str]], dict[str, int]]:
    """构造「类目 → (core_word, qualifier)」与「core_word → 成员数」。

    **一级类目名单以实时表为准**（`level1_names`），不再拿 `category_naming.json`
    里那份快照当权威 —— 表里新增/改名后快照必然过期（2026-12-10 用户定）。

    规则文件只剩两种「人工语义补充」的作用：
    - `families`：登记过的族（core_word + 成员）；
    - `core_overrides`：后缀关系推不出来的特例（如 涂色礼盒 → core=礼盒）。
    其余一级类目用**已知 core_word 的后缀匹配**自动推导（`圆环挂饰` → core=挂饰）。

    Args:
        rules: 规则视图。
        level1_names: 实时表里的一级类目名；None 时退回规则文件快照（仅供单测）。

    Returns:
        两个映射；推不出族关系时 core 取全名、qualifier 为空。
    """
    core_of: dict[str, tuple[str, str]] = {}
    known_cores: set[str] = set()
    for family in rules.naming.get("families", {}).values():
        core = normalize(str(family.get("core_word", "")))
        if core:
            known_cores.add(core)
        for member, qualifier in (family.get("members") or {}).items():
            core_of[normalize(member)] = (core, normalize(str(qualifier)))
    for name, item in (rules.naming.get("core_overrides") or {}).items():
        core_of[normalize(name)] = (
            normalize(str(item.get("core", ""))),
            normalize(str(item.get("qualifier", ""))),
        )
        known_cores.add(core_of[normalize(name)][0])
    names = tuple(level1_names if level1_names is not None else rules.naming.get("level1_all") or ())
    return _derive(names, core_of, known_cores)


def _derive(
    names: Sequence[str],
    core_of: dict[str, tuple[str, str]],
    known_cores: set[str],
) -> tuple[dict[str, tuple[str, str]], dict[str, int]]:
    """按实时一级名单补齐未登记的 core，并统计各 core 的成员数。

    返回的 `core_of` **只保留当前表里真实存在的一级类目** —— 规则文件里登记过、
    但表里已经改名的条目不再出现在映射里（避免拿过期快照当权威）。
    """
    counts: dict[str, int] = {}
    live: dict[str, tuple[str, str]] = {}
    for name in names:
        key = normalize(str(name))
        if not key:
            continue
        if key not in core_of:
            suffix = max(
                (core for core in known_cores if key.endswith(core) and len(key) > len(core)),
                key=len,
                default="",
            )
            core_of[key] = (suffix, key[: -len(suffix)]) if suffix else (key, "")
        live[key] = core_of[key]
        core = core_of[key][0]
        counts[core] = counts.get(core, 0) + 1
    return live, counts
