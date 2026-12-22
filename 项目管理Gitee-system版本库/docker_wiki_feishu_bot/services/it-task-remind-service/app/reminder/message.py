# -*- coding: utf-8 -*-
"""把待提醒任务渲染成一条群消息（含真 @ 标签）。"""
from __future__ import annotations

PRIORITY_ORDER = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}


def _sort_key(task: dict) -> tuple:
    return (PRIORITY_ORDER.get(task.get("priority") or "P9", 9),
            task.get("task_name") or "")


def render(targets: list[dict], today: str) -> str:
    """targets: [{name, open_id|None, status, tasks:[{task_name,department,priority,due}]}]"""
    total = sum(len(t["tasks"]) for t in targets)
    lines = [f"【IT任务提醒】{today} · 未开始 {total} 项", ""]
    for person in sorted(targets, key=lambda t: t.get("name") or ""):
        lines.extend(_render_person(person))
        lines.append("")
    lines.append(f"共 {len(targets)} 人 / {total} 项。状态改为「进行中」后，次日不再提醒。")
    return "\n".join(lines).strip()


def _render_person(person: dict) -> list[str]:
    name = person.get("name") or "未知"
    open_id = person.get("open_id")
    if open_id:
        head = f'<at user_id="{open_id}">{name}</at>'
    else:
        head = f"{name}（群内未匹配到该成员，请人工确认）"
    tasks = sorted(person.get("tasks") or [], key=_sort_key)
    lines = [f"{head}：{len(tasks)} 项"]
    for task in tasks:
        lines.append("  · " + _render_task(task))
    return lines


def _render_task(task: dict) -> str:
    prio = task.get("priority") or "-"
    name = task.get("task_name") or "(无任务名)"
    dept = task.get("department") or ""
    text = f"[{prio}] {name}"
    if dept:
        text += f"（{dept}）"
    due = task.get("due") or ""
    if due:
        text += f" 预计 {due}"
    return text
