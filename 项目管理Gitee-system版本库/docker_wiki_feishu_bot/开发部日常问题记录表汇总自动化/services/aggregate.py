"""统计与校验（纯函数，无 IO）。

铁律：**只在"当次真正要汇总的记录"上做校验** —— 历史行里的脏值不该阻断本次汇总。
"""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Iterable, Sequence

from exceptions import DataError, DirtyModuleError, UnknownRoleError
from models import NONE_TEXT, DailyRecord
from utils import compact, multiline

BLANK_LABEL = "（空）"


def validate_for_summary(
    records: Sequence[DailyRecord], module_names: Iterable[str], role_names: Iterable[str]
) -> None:
    """校验待汇总记录的问题模块与人员类型。

    Args:
        records: **本次要汇总的**记录（已按 `H=是` + 周区间过滤）。
        module_names: 允许的模块列（来自线上表头）。
        role_names: 允许的人员类型（业务枚举）。

    Raises:
        DirtyModuleError: 模块值不在表头模块列内（含空值）。
        UnknownRoleError: 人员类型不在枚举内。
    """
    modules = set(module_names)
    roles = set(role_names)
    bad_modules = [
        (record.row_no, record.person, record.module or BLANK_LABEL)
        for record in records
        if record.module not in modules
    ]
    if bad_modules:
        raise DirtyModuleError(bad_modules)
    bad_roles = [
        (record.row_no, record.person, record.role)
        for record in records
        if record.role not in roles
    ]
    if bad_roles:
        raise UnknownRoleError(bad_roles)


def count_by_role(
    records: Sequence[DailyRecord], module_names: Iterable[str]
) -> dict[str, dict[str, int]]:
    """按人员类型分组统计各模块条数。

    Args:
        records: 待汇总记录（调用方保证模块值合法）。
        module_names: 模块列顺序。

    Returns:
        `{人员类型: {模块: 条数}}`——只保留非零项；顺序按记录里首次出现。
    """
    grouped: OrderedDict[str, dict[str, int]] = OrderedDict()
    for record in records:
        counts = grouped.setdefault(record.role, dict.fromkeys(module_names, 0))
        counts[record.module] = counts.get(record.module, 0) + 1
    return {
        role: {name: value for name, value in counts.items() if value}
        for role, counts in grouped.items()
    }


def build_details(records: Sequence[DailyRecord]) -> str:
    """生成明细文本：按源表行序去重 + 逐条加序号 + 换行。

    Args:
        records: 同一人员类型的记录（行序即源表顺序）。

    Returns:
        形如 `1. xxx\\n2. yyy`；无内容返回空串。

    Note:
        简述内部的换行会压成空格，避免与"每条一行"的编号混在一起。
    """
    seen: set[str] = set()
    lines: list[str] = []
    for record in records:
        key = compact(record.brief)
        if not key or key == compact(NONE_TEXT) or key in seen:
            continue
        seen.add(key)
        text = multiline(record.brief).replace("\n", " ").strip()
        lines.append(f"{len(lines) + 1}. {text}")
    return "\n".join(lines)


def last_record_by_person(records: Sequence[DailyRecord]) -> dict[str, DailyRecord]:
    """每个人员最后一行记录（表格向下追加，最后一行即最新填的）。

    Args:
        records: 全部源表记录。

    Returns:
        `{人员: 最后一条记录}`。
    """
    latest: dict[str, DailyRecord] = {}
    for record in records:
        latest[record.person] = record
    return latest


def records_of_day(records: Sequence[DailyRecord], day: object) -> list[DailyRecord]:
    """筛出某一天的记录。

    Args:
        records: 全部源表记录。
        day: 目标日期（`datetime.date`）。

    Returns:
        该日的记录列表。
    """
    return [record for record in records if record.day == day]


def unknown_role_items(records: Sequence[DailyRecord], role_names: Iterable[str]) -> list[tuple[int, str, str]]:
    """挑出人员类型不在枚举内的记录（用于告警，不抛错）。

    Args:
        records: 全部源表记录。
        role_names: 允许的角色。

    Returns:
        `[(行号, 人员, 角色)]`，可为空。
    """
    roles = set(role_names)
    return [
        (record.row_no, record.person, record.role)
        for record in records
        if record.role and record.role not in roles
    ]


__all__ = [
    "BLANK_LABEL",
    "DataError",
    "build_details",
    "count_by_role",
    "last_record_by_person",
    "records_of_day",
    "unknown_role_items",
    "validate_for_summary",
]
