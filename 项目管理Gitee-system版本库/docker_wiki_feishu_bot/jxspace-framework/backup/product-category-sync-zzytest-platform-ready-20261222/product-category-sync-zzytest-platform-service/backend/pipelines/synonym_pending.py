"""「新建一级类目」的待确认同义词记录。

词源校验能拦住「凭空取词」，同名校验能拦住「与现有同名」；
但没登记过的换字近义（挂件 / 挂饰 这类）本地认不出 —— 这里把每次**新建一级**
连同品名、最近似的 3 个现有一级记到 `_work/synonyms_pending.jsonl`，
由人确认是同一物后补进 `backend/rules/synonym_pairs.json`，下次就是本地硬约束。
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from ..models import CategorySource
from .char_match import char_hit

__all__ = ["near_warnings", "nearest_level1", "notes_of", "record_new_level1"]

_MAX_NEAREST = 3
_NEAR_FLOOR = 0.5


def nearest_level1(name: str, level1_names: Sequence[str], *, limit: int = _MAX_NEAREST) -> list[str]:
    """与 `name` 字符覆盖率最高的现有几个一级类目（用于人工判断是不是同一物）。

    Args:
        name: 新建的一级名。
        level1_names: 现有全部一级类目名。
        limit: 返回条数上限。

    Returns:
        按覆盖率降序的现有类目名列表；都不像时为空。
    """
    scored: list[tuple[float, str]] = []
    for other in level1_names:
        if other == name:
            continue
        hit = char_hit(name, other, floor=_NEAR_FLOOR, min_chars=2)
        if hit is not None:
            scored.append((float(hit[0]), other))
    scored.sort(reverse=True)
    return [other for _score, other in scored[:limit]]


def _existing_keys(path: Path) -> set[tuple[str, str]]:
    """已记录的 `(一级, 品名)` 集合（读失败当作空）。"""
    if not path.is_file():
        return set()
    keys: set[tuple[str, str]] = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict):
            keys.add((str(row.get("level1") or ""), str(row.get("product") or "")))
    return keys


def _strip_parent(name: str, parent: str) -> str:
    """去掉末尾的直属上级全名，取特色词部分。"""
    text, head = str(name), str(parent or "")
    if head and len(text) > len(head) and text.endswith(head):
        return text[: -len(head)]
    return text


def near_warnings(result: Any, index: Any) -> tuple[str, ...]:
    """新建类目与现有名「字符近似」的提醒（**只提醒，不拦截**）。

    换字近义（挂件 / 挂饰、手推车 / 小汽车）本地认不出；硬拦会误伤
    （实测过 0.60 / 0.71 的误报），所以只在 `plan.warnings` 里给一句，
    由人工或群消息核对；确认是同一物后手写 `synonym_pairs.json` 变成硬约束。

    Args:
        result: AI 判断结果（取三级类目名与 `category_source`）。
        index: 类目知识库（取现有一级名与同族二三级名）。

    Returns:
        提醒文本元组；不近似或非新建时为空。
    """
    if index is None or result.category_source is not CategorySource.PROPOSED:
        return ()
    notes: list[str] = []
    name1 = str(result.level1 or "")
    if name1:
        near = nearest_level1(name1, [n.path.level1 for n in index.nodes])
        if near:
            notes.append(
                f"新建一级「{name1}」与现有「{'、'.join(near)}」名称近似（仅提醒，请人工确认是否同一物）"
            )
    for label, name, parent in (
        ("二级", result.level2, name1),
        ("三级", result.level3, str(result.level2 or "")),
    ):
        if not name or not parent:
            continue
        own = _strip_parent(str(name), parent)
        hits: list[str] = []
        for node in index.nodes:
            if label == "二级":
                if node.path.level1 != parent or not node.path.level2:
                    continue
                other = _strip_parent(node.path.level2, node.path.level1)
            else:
                if node.path.level1 != name1 or node.path.level2 != parent:
                    continue
                if not node.path.level3:
                    continue
                other = _strip_parent(node.path.level3, node.path.level2)
            if other and other != own and char_hit(own, other, floor=_NEAR_FLOOR, min_chars=2):
                hits.append(other)
        if hits:
            unique = "、".join(dict.fromkeys(hits))
            notes.append(
                f"新建{label}「{name}」与现有「{unique}」名称近似（仅提醒，请人工确认是否同一物）"
            )
    return tuple(notes)


def notes_of(rows: Sequence[Mapping[str, Any]]) -> dict[str, str]:
    """把待确认行转成群消息里的告警：产品名 → 一句话（无近似候选就不提）。"""
    out: dict[str, str] = {}
    for row in rows:
        near = "、".join(str(x) for x in (row.get("nearest_level1") or []))
        if not near:
            continue
        out[str(row.get("product") or "")] = (
            f"新建一级「{row.get('level1')}」，与现有「{near}」名称近似，请确认是否同一物"
        )
    return out


def record_new_level1(
    plans: Iterable[Any],
    *,
    index: Any,
    path: Path,
) -> list[dict[str, Any]]:
    """把本轮「新建一级」追加进待确认清单（同一 `(一级, 品名)` 只记一次）。

    Args:
        plans: 本轮分类计划。
        index: 类目知识库（取现有全部一级）。
        path: 落盘文件（jsonl，UTF-8，追加）。

    Returns:
        本次实际新增的行（供群消息渲染「疑似近义」告警）。
    """
    existing = set(getattr(index, "level1_names", ()) or ())
    names = tuple(getattr(index, "level1_names", ()) or ())
    known = _existing_keys(path)
    rows: list[dict[str, Any]] = []
    for plan in plans:
        if getattr(plan, "category_source", None) is not CategorySource.PROPOSED:
            continue
        category = getattr(plan, "category", None)
        name = str(getattr(category, "level1", "") or "")
        if not name or name in existing:
            continue
        key = (name, str(plan.draft.product_name))
        if key in known:
            continue
        known.add(key)
        rows.append(
            {
                "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
                "level1": name,
                "product": plan.draft.product_name,
                "reason": str(getattr(plan, "reason", ""))[:200],
                "nearest_level1": nearest_level1(name, names),
            }
        )
    if not rows:
        return []
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    return rows
