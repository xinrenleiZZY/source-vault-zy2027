from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Iterator

from .models import ApprovalMetadata, LeaveFact, MakeupFact, OvertimeFact
from .rules import (
    convert_leave_hours,
    normalize_leave_type,
    parse_date,
    parse_datetime,
    round_leave_hours,
)


def _walk(nodes: list[Any]) -> Iterator[dict[str, Any]]:
    for node in nodes:
        if not isinstance(node, dict):
            continue
        yield node
        children = node.get("children")
        if isinstance(children, list):
            yield from _walk(children)


def _group_values(form: list[Any], types: tuple[str, ...]) -> list[dict[str, Any]]:
    values: list[dict[str, Any]] = []
    for node in _walk(form):
        widget_type = str(node.get("type") or "")
        if not any(widget_type == item or widget_type.startswith(item) for item in types):
            continue
        value = node.get("value")
        if isinstance(value, dict):
            values.append(value)
        elif isinstance(value, list):
            values.extend(item for item in value if isinstance(item, dict))
    return values


def _first_text(value: dict[str, Any], *keys: str) -> str:
    for key in keys:
        item = value.get(key)
        if item not in (None, ""):
            return str(item).strip()
    return ""


def parse_leave_facts(
    form: list[Any],
    *,
    company_id: str,
    employee_id: str,
    instance_code: str,
    serial_number: str,
    status: str,
    approval: ApprovalMetadata | None = None,
) -> list[LeaveFact]:
    facts: list[LeaveFact] = []
    for value in _group_values(form, ("leaveGroup",)):
        leave_type = _first_text(value, "name", "leaveName", "leave_type")
        if not leave_type:
            continue
        try:
            raw_hours = convert_leave_hours(
                value.get("interval"),
                value.get("unit"),
            )
        except ValueError:
            continue
        category = normalize_leave_type(leave_type)
        facts.append(
            LeaveFact(
                company_id=company_id,
                employee_id=employee_id,
                instance_code=instance_code,
                serial_number=serial_number,
                leave_type=leave_type,
                category=category,
                start_at=parse_datetime(value.get("start")),
                end_at=parse_datetime(value.get("end")),
                raw_hours=raw_hours,
                counted_hours=round_leave_hours(category, raw_hours),
                unit=str(value.get("unit") or ""),
                reason=str(value.get("reason") or ""),
                status=status,
                approval=approval or ApprovalMetadata(),
            )
        )
    return facts


def _nested_date(value: Any) -> date | None:
    if isinstance(value, dict):
        for key, item in value.items():
            if "date" in key.lower():
                parsed = parse_date(item)
                if parsed:
                    return parsed
        for item in value.values():
            parsed = _nested_date(item)
            if parsed:
                return parsed
    elif isinstance(value, list):
        for item in value:
            parsed = _nested_date(item)
            if parsed:
                return parsed
    return None


def _structured_text(value: Any) -> str:
    if isinstance(value, dict):
        return str(value.get("text") or value.get("value") or "").strip()
    return str(value or "").strip()


def parse_makeup_facts(
    form: list[Any],
    *,
    company_id: str,
    employee_id: str,
    instance_code: str,
    serial_number: str,
    status: str,
    approval: ApprovalMetadata | None = None,
) -> list[MakeupFact]:
    values = _group_values(form, ("remedyGroup",))
    if not values:
        return []
    facts: list[MakeupFact] = []
    for value in values:
        date_text = _structured_text(value.get("widgetRemedyGroupV2RemedyDate"))
        time_text = _structured_text(value.get("widgetRemedyGroupV2RemedyTime"))
        clock_text = _structured_text(value.get("widgetRemedyGroupV2ClockTime"))
        facts.append(
            MakeupFact(
                company_id=company_id,
                employee_id=employee_id,
                instance_code=instance_code,
                remedy_date=_nested_date(value),
                remedy_time=" ".join(item for item in (date_text, time_text) if item),
                reason=str(value.get("widgetRemedyGroupV2Reason") or "").strip(),
                clock_time=clock_text,
                punch_no=_first_text(value, "punchNo"),
                work_type=_first_text(value, "workType"),
                serial_number=serial_number,
                status=status,
                approval=approval or ApprovalMetadata(),
            )
        )
    return facts


def parse_overtime_facts(
    form: list[Any],
    *,
    company_id: str,
    employee_id: str,
    instance_code: str,
    serial_number: str,
    status: str,
    approval: ApprovalMetadata | None = None,
) -> list[OvertimeFact]:
    facts: list[OvertimeFact] = []
    for value in _group_values(form, ("workGroup",)):
        overtime_type = _first_text(value, "name", "workType", "overtime_type")
        day_type = _first_text(value, "dateType", "dayType", "date_type")
        try:
            hours = convert_leave_hours(
                value.get("interval", value.get("duration")),
                value.get("unit"),
            )
        except ValueError:
            continue
        facts.append(
            OvertimeFact(
                company_id=company_id,
                employee_id=employee_id,
                instance_code=instance_code,
                serial_number=serial_number,
                overtime_type=overtime_type,
                day_type=day_type,
                hours=hours,
                unit=str(value.get("unit") or ""),
                start_at=parse_datetime(value.get("start")),
                end_at=parse_datetime(value.get("end")),
                reason=str(value.get("reason") or ""),
                status=status,
                approval=approval or ApprovalMetadata(),
            )
        )
    return facts


def build_approval_metadata(
    detail: dict[str, Any],
    names_by_user_id: dict[str, str],
) -> ApprovalMetadata:
    created = _millis_datetime(detail.get("start_time"))
    completed = _millis_datetime(detail.get("end_time"))
    tasks = detail.get("task_list") or []
    approvers: list[str] = []
    handlers: list[str] = []
    current: list[str] = []
    nodes: list[str] = []
    for task in tasks:
        user_id = str(task.get("user_id") or "")
        name = names_by_user_id.get(user_id, user_id)
        status = str(task.get("status") or "")
        if name:
            approvers.append(name)
        if status in {"APPROVED", "DONE"} and name:
            handlers.append(name)
        if status == "PENDING" and name:
            current.append(name)
        node = str(task.get("node_name") or "").strip()
        if node and node not in nodes:
            nodes.append(node)
    records: list[str] = []
    for event in sorted(detail.get("timeline") or [], key=lambda x: str(x.get("create_time") or "")):
        user_id = str(event.get("user_id") or "")
        name = names_by_user_id.get(user_id, user_id)
        label = _TIMELINE_LABELS.get(str(event.get("type") or ""), str(event.get("type") or ""))
        event_time = _millis_datetime(event.get("create_time"))
        records.append(f"{name}|{label}|{event_time.isoformat() if event_time else ''}")
    return ApprovalMetadata(
        approval_name=str(detail.get("approval_name") or ""),
        created_at=created,
        completed_at=completed,
        department_id=str(detail.get("department_id") or ""),
        history_approvers=";".join(dict.fromkeys(approvers)),
        history_handlers=";".join(dict.fromkeys(handlers)),
        approval_records=";".join(records),
        current_handlers=";".join(dict.fromkeys(current)),
        approval_nodes="、".join(nodes),
        approval_people_count=len(tasks) if tasks else None,
        approval_duration=_duration_text(created, completed),
    )


_TIMELINE_LABELS = {
    "START": "发起审批",
    "PASS": "同意",
    "AUTO_PASS": "自动通过",
    "REJECT": "拒绝",
    "AUTO_REJECT": "自动拒绝",
    "TRANSFER": "转交",
    "ROLLBACK": "退回",
    "CANCEL": "撤回",
    "DELETE": "删除",
    "CC": "抄送",
}


def _millis_datetime(value: Any) -> datetime | None:
    try:
        millis = int(str(value))
    except (TypeError, ValueError):
        return None
    if millis <= 0:
        return None
    return datetime.fromtimestamp(millis / 1000, tz=timezone.utc)


def _duration_text(start: datetime | None, end: datetime | None) -> str:
    if not start or not end or end < start:
        return ""
    total = int((end - start).total_seconds())
    hours, remainder = divmod(total, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours}h{minutes}m{seconds}s"


def parse_leave_fact_list(
    form: list[Any],
    **kwargs: str,
) -> list[LeaveFact]:
    """Typed alias retained for callers that prefer explicit return types."""
    return parse_leave_facts(form, **kwargs)


def zero_hours_decimal() -> Decimal:
    return Decimal("0")


def form_timestamp(value: datetime | None) -> int | None:
    return int(value.timestamp() * 1000) if value else None
