# -*- coding: utf-8 -*-
"""配置：人员名单、群/主管、工作日、列名、数据源与状态路径。"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .workcal import WorkCalendar


@dataclass(frozen=True)
class Person:
    name: str
    mentor: str | None = None
    active: bool = True


@dataclass
class Config:
    group: str = "开发群"
    supervisor: str = ""
    newcomers: list[Person] = field(default_factory=list)
    workdays: list[int] = field(default_factory=lambda: [0, 1, 2, 3, 4, 5])
    holidays: list[str] = field(default_factory=list)
    extra_workdays: list[str] = field(default_factory=list)
    columns: dict = field(default_factory=lambda: {"name": "设计人员", "date": "日期"})
    table: dict = field(default_factory=lambda: {"type": "csv", "path": "data/tracking.csv"})
    plans: dict = field(default_factory=lambda: {"type": "json", "path": "data/plans.json"})
    source: dict = field(default_factory=dict)
    notify: dict = field(default_factory=dict)
    open_ids: dict = field(default_factory=dict)
    state_path: str = "data/state.json"
    bare_one_confirms_all: bool = True
    ack_on_confirm: bool = True
    base_dir: Path = field(default_factory=Path.cwd)

    # ---------- 查询 ----------
    @property
    def active_newcomers(self) -> list[Person]:
        return [p for p in self.newcomers if p.active]

    def mentor_of(self, name: str) -> str | None:
        for p in self.newcomers:
            if p.name == name:
                return p.mentor
        return None

    def is_newcomer(self, name: str) -> bool:
        return any(p.name == name for p in self.newcomers)

    def path(self, value: str) -> Path:
        p = Path(value)
        return p if p.is_absolute() else (self.base_dir / p)

    def calendar(self) -> WorkCalendar:
        return WorkCalendar(self.workdays, self.holidays, self.extra_workdays)

    # ---------- 加载 ----------
    @classmethod
    def load(cls, path) -> "Config":
        cfg_path = Path(path)
        raw = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
        people = [
            Person(name=item["name"], mentor=item.get("mentor"), active=item.get("active", True))
            for item in raw.get("newcomers", [])
        ]
        known = {f.name for f in cls.__dataclass_fields__.values()}
        kwargs = {k: v for k, v in raw.items() if k in known}
        kwargs["newcomers"] = people
        kwargs["base_dir"] = cfg_path.resolve().parent
        return cls(**kwargs)
