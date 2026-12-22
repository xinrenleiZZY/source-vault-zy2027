# -*- coding: utf-8 -*-
"""基础信息校验：只核「姓名」与「行数 vs 带教标注任务数」。"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from .config import Config


def norm_name(value) -> str:
    s = str(value or "")
    for ch in ("\u3000", "\u00a0", " ", "\t", "\r", "\n"):
        s = s.replace(ch, "")
    return s.casefold()


@dataclass
class PersonStatus:
    name: str
    mentor: str | None
    rows: int
    expected: int | None
    notes: list[str] = field(default_factory=list)

    @property
    def row_ok(self) -> bool | None:
        return None if self.expected is None else self.rows == self.expected

    @property
    def required(self) -> bool:
        """没标注任务数的人不参与催填（由 17:00 提醒带教核对）。"""
        return self.expected is not None and self.expected > 0

    @property
    def ok(self) -> bool:
        return not self.notes and self.row_ok is not False


@dataclass
class Report:
    date: date
    statuses: dict[str, PersonStatus]
    unknown: list[str]
    undated: int
    issues: list[str]

    @property
    def missing(self) -> list[str]:
        return [s.name for s in self.statuses.values() if s.required and s.rows == 0]

    @property
    def filled(self) -> list[str]:
        return [s.name for s in self.statuses.values() if s.rows > 0]

    @property
    def unassigned(self) -> list[str]:
        """名单里有、今天读不到任务标注（可能带教漏分配）。"""
        return [s.name for s in self.statuses.values()
                if s.mentor and s.expected is None]

    def summary_line(self) -> str:
        return f"应填 {len(self.statuses)} 人，已填 {len(self.filled)} 人，未填 {len(self.missing)} 人"


def validate(rows, cfg: Config, plan: dict, day: date) -> Report:
    by_name: dict[str, int] = {}
    undated = 0
    for row in rows:
        if row.day is None:
            undated += 1
            continue
        if row.day != day:
            continue
        key = norm_name(row.name)
        if not key:
            continue
        by_name[key] = by_name.get(key, 0) + 1

    roster = {norm_name(p.name): p for p in cfg.newcomers}
    unknown = [k for k in by_name if k not in roster]

    statuses: dict[str, PersonStatus] = {}
    for person in cfg.active_newcomers:
        rows_count = by_name.get(norm_name(person.name), 0)
        expected = None
        if norm_name(person.name) in {norm_name(k) for k in plan}:
            for k, v in plan.items():
                if norm_name(k) == norm_name(person.name):
                    expected = int(v)
        notes: list[str] = []
        if not person.mentor:
            notes.append("带教未填")
        if expected is None:
            notes.append("带教未标注任务数")
        elif rows_count != expected:
            notes.append(f"行数 {rows_count} / 应 {expected}")
        statuses[person.name] = PersonStatus(
            name=person.name, mentor=person.mentor, rows=rows_count,
            expected=expected, notes=notes)

    issues: list[str] = []
    if not cfg.newcomers:
        issues.append("名单区为空，无法催填")
    if unknown:
        issues.append("姓名不在名单：" + "、".join(sorted(unknown)))
    if undated:
        issues.append(f"有 {undated} 行日期无法识别")
    for st in statuses.values():
        if st.notes:
            issues.append(f"{st.name}：" + "；".join(st.notes))
    return Report(date=day, statuses=statuses, unknown=unknown, undated=undated, issues=issues)
