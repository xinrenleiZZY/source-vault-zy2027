"""填写检查：把"某人当天填得有问题"判定出来。

判定优先级（设计方案 §3.1，**一人只报一条**）：
`BAD_DATE`（他最后一行日期写错）> `INCOMPLETE`（当天有记录但缺字段）> `NOT_RECORDED`（当天没记录）。
"""

from __future__ import annotations

from collections.abc import Sequence

from models import DailyRecord, FillIssue, IssueKind


def find_issue(
    person: str,
    today_records: Sequence[DailyRecord],
    last_record: DailyRecord | None,
) -> FillIssue | None:
    """判定某人当天是否存在填写问题。

    Args:
        person: 人员姓名（短名）。
        today_records: 该人当天的记录（可能多条）。
        last_record: 该人**最后一行**记录（用于"日期无法识别"判定）。

    Returns:
        问题对象；填写正常返回 None。
    """
    if last_record is not None and last_record.has_bad_day:
        return FillIssue(
            name=person, kind=IssueKind.BAD_DATE, raw_day=last_record.raw_day
        )
    if any(record.is_complete for record in today_records):
        return None
    if today_records:
        missing = today_records[0].missing_fields()
        return FillIssue(name=person, kind=IssueKind.INCOMPLETE, missing=tuple(missing))
    return FillIssue(name=person, kind=IssueKind.NOT_RECORDED)


def records_of(records: Sequence[DailyRecord], person: str) -> list[DailyRecord]:
    """筛出某人的记录（保持行序）。

    Args:
        records: 记录集合。
        person: 人员姓名（短名）。

    Returns:
        该人的记录列表。
    """
    return [record for record in records if record.person == person]


__all__ = ["find_issue", "records_of"]
