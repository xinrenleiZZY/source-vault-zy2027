"""产品部 - 任务分析服务"""
from datetime import date, datetime, timedelta
from typing import Any

TARGET_PROGRESS = {"未开始", "进行中"}
MODE_META = {
    "模式1（首次提醒）": ("你有任务需要在明天前确认进度",
                      "以下是**明天截止**、需要你提前确认进度的任务："),
    "模式2（再次提醒）": ("你有任务需要在今天内确认进度",
                      "以下是在**今天（{date}）截止**、需要你确认当天是否能提交初稿的任务："),
    "模式3（最终提醒）": ("你有任务初稿时间尚未填写",
                      "以下是在**今天（{date}）截止**但尚未填写「能够给到初稿的时间」的任务，请开发判断是否继续等待或更换设计承接："),
    "模式4（逾期提醒）": ("任务异常，已逾期，尽快跟进",
                      "以下是在**今天（{date}）截止**但尚未填写「原因」的任务，任务异常，请尽快跟进："),
}


def parse_date(val) -> date | None:
    if not val:
        return None
    if isinstance(val, (int, float)):
        ts = int(val)
        if 1_000_000_000_000 <= ts <= 9_999_999_999_999:
            return datetime.fromtimestamp(ts / 1000).date()
        if 10_000_000_000 <= ts <= 99_999_999_999:
            return datetime.fromtimestamp(ts).date()
    s = str(val).strip().split("--")[0].split(" ")[0]
    for fmt in ("%Y-%m-%d", "%Y.%m.%d", "%Y/%m/%d"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def check_mode(task: dict, today: date, mode: str) -> bool:
    end = parse_date(task.get("要求结束时间"))
    if mode == "1":
        return end == today + timedelta(days=1) if end else False
    elif mode == "2":
        return end == today if end else False
    elif mode == "3":
        if end is None or end != today:
            return False
        draft = (task.get("能够给到初稿的时间") or "").strip()
        return draft == ""
    elif mode == "4":
        if end is None or end != today:
            return False
        reason = (task.get("原因") or "").strip()
        return reason == ""
    return False


# ============================================================
# 异常任务判断（用于异常任务清单汇总与自动标黄）
# ============================================================

def is_overdue(task: dict, today: date) -> bool:
    """超过要求结束时间（结束时间早于今天），且进度≠已完成/已交初稿"""
    progress = (task.get("进度") or "").strip()
    if progress in {"已完成", "已交初稿"}:
        return False
    end = parse_date(task.get("要求结束时间"))
    if not end:
        return False
    return end < today


def is_missing_reason(task: dict, today: date) -> bool:
    """到期未填写原因：结束时间 <= 今天 且 原因为空，且进度≠已完成/已交初稿"""
    progress = (task.get("进度") or "").strip()
    if progress in {"已完成", "已交初稿"}:
        return False
    end = parse_date(task.get("要求结束时间"))
    if not end or end > today:
        return False
    reason = (task.get("原因") or "").strip()
    return reason == ""


def is_pending_confirm(task: dict) -> bool:
    """进度为「待确认」的设计任务"""
    return (task.get("进度") or "").strip() == "待确认"


def is_overdue_no_reason(task: dict, today: date) -> bool:
    """标黄条件：进度未完成且未交初稿 + 超过要求结束时间 + 未填写原因"""
    progress = (task.get("进度") or "").strip()
    if progress in {"已完成", "已交初稿"}:
        return False
    end = parse_date(task.get("要求结束时间"))
    if not end or end >= today:  # 必须已超过结束时间
        return False
    reason = (task.get("原因") or "").strip()
    return reason == ""


def classify_abnormal(task: dict, today: date) -> list[str]:
    """返回任务命中的异常类型标签列表：逾期 / 原因未填 / 待确认"""
    labels = []
    if is_overdue(task, today):
        labels.append("逾期")
    if is_missing_reason(task, today):
        labels.append("原因未填")
    if is_pending_confirm(task):
        labels.append("待确认")
    return labels


def collect_abnormal_tasks(records: list[dict], today: date) -> dict:
    """汇总异常任务清单，返回 {overdue, no_reason, pending, all}"""
    overdue, no_reason, pending = [], [], []
    for t in records:
        labels = classify_abnormal(t, today)
        if not labels:
            continue
        item = extract_fields(t)
        item["异常类型"] = "、".join(labels)
        if "逾期" in labels:
            overdue.append(item)
        if "原因未填" in labels:
            no_reason.append(item)
        if "待确认" in labels:
            pending.append(item)
    # 去重合并
    seen = set()
    all_tasks = []
    for t in overdue + no_reason + pending:
        key = (t.get("产品名", "").strip(), str(t.get("要求结束时间", "")).strip())
        if key not in seen:
            seen.add(key)
            all_tasks.append(t)
    return {"overdue": overdue, "no_reason": no_reason,
            "pending": pending, "all": all_tasks}


def get_persons(task: dict) -> list[tuple[str, str]]:
    persons = []
    follower = task.get("跟进负责人", "")
    if follower:
        persons.append(("跟进负责人", follower))
    developer = task.get("负责人（开发）", "")
    if developer:
        persons.append(("负责人（开发）", developer))
    return persons


def extract_fields(task: dict) -> dict:
    return {
        "产品名": task.get("产品名", ""),
        "跟进负责人": task.get("跟进负责人", ""),
        "负责人（开发）": task.get("负责人（开发）", ""),
        "进度": task.get("进度", ""),
        "要求结束时间": task.get("要求结束时间", ""),
        "能够给到初稿的时间": task.get("能够给到初稿的时间", "") or "（空）",
    }


def build_card_table(tasks: list[dict]) -> dict:
    columns = [{"name": f"c{i}", "display_name": col, "data_type": "text"}
               for i, col in enumerate(["产品名", "跟进负责人", "要求结束时间", "进度", "负责人（开发）", "能够给到初稿的时间"])]
    rows = [{"c0": t.get("产品名", "-"), "c1": t.get("跟进负责人", "-"),
             "c2": str(t.get("要求结束时间", "-")), "c3": t.get("进度", "-"),
             "c4": t.get("负责人（开发）", "-"),
             "c5": t.get("能够给到初稿的时间", "-") or "（空）"} for t in tasks]
    return {"tag": "table", "page_size": 10, "header_style": {"background_style": "grey", "bold": True},
            "columns": columns, "rows": rows}


def build_card(mode: str, tasks_by_progress: dict, today: date) -> tuple:
    _names = {"1": "首次提醒", "2": "再次提醒", "3": "最终提醒", "4": "逾期提醒"}
    meta = MODE_META.get(f"模式{mode}（{_names.get(mode, '')}）")
    if not meta:
        return None, None, set()
    all_tasks = []
    for p in ("未开始", "进行中"):
        all_tasks.extend(tasks_by_progress.get(p, []))
    if not all_tasks:
        return None, None, set()
    title, summary_tpl = meta
    elements = [
        {"tag": "div", "text": {"tag": "lark_md", "content": summary_tpl.format(date=today.isoformat())}},
        {"tag": "hr"},
        build_card_table(all_tasks),
    ]
    update_keys = set()
    for t in all_tasks:
        update_keys.add((t.get("产品名", "").strip(), str(t.get("要求结束时间", "")).strip()))
    return title, elements, update_keys
