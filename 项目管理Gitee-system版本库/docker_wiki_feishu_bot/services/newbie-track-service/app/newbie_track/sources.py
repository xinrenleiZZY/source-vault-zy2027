# -*- coding: utf-8 -*-
"""数据源：跟踪表（CSV / XLSX）与带教计划（JSON）。接系统时换这里。"""
from __future__ import annotations

import csv
import json
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from .timeutil import parse_date


@dataclass
class Row:
    name: str
    day: date | None
    raw: dict = field(default_factory=dict)


def cell_text(value) -> str:
    """飞书单元格可能是字符串/数字/富文本列表/链接对象。"""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, list):
        return "".join(cell_text(x) for x in value)
    if isinstance(value, dict):
        return str(value.get("text") or value.get("link") or "")
    return str(value)


class CsvTable:
    def __init__(self, path, columns: dict):
        self.path = Path(path)
        self.columns = columns

    def _read(self) -> list[dict]:
        for enc in ("utf-8-sig", "gbk"):
            try:
                with self.path.open(newline="", encoding=enc) as fh:
                    return list(csv.DictReader(fh))
            except UnicodeDecodeError:
                continue
        return []

    def rows_on(self, day: date) -> list[Row]:
        name_col = self.columns.get("name", "设计人员")
        date_col = self.columns.get("date", "日期")
        out: list[Row] = []
        for item in self._read():
            name = (item.get(name_col) or "").strip()
            if not name:
                continue
            out.append(Row(name=name, day=parse_date(item.get(date_col)), raw=item))
        return out


class XlsxTable(CsvTable):
    """依赖 openpyxl；没装时给出明确报错。"""

    def _read(self) -> list[dict]:
        try:
            from openpyxl import load_workbook
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError("读取 xlsx 需要 openpyxl：pip install openpyxl") from exc
        wb = load_workbook(self.path, data_only=True, read_only=True)
        ws = wb[self.path.stem if self.path.stem in wb.sheetnames else wb.sheetnames[0]]
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            return []
        header = [str(c or "").strip() for c in rows[0]]
        return [dict(zip(header, r, strict=False)) for r in rows[1:]]


class JsonPlans:
    """plans.json: {"2026-12-01": {"张三": 3, "赵七": 2}}"""

    def __init__(self, path):
        self.path = Path(path)

    def on(self, day: date) -> dict:
        if not self.path.exists():
            return {}
        raw = json.loads(self.path.read_text(encoding="utf-8-sig"))
        return raw.get(day.isoformat(), {})


def build_table(spec: dict):
    kind = (spec.get("type") or "csv").lower()
    path = spec["path"]
    cols = spec.get("columns") or {}
    if kind == "xlsx":
        return XlsxTable(path, cols)
    return CsvTable(path, cols)


def build_plans(spec: dict):
    return JsonPlans(spec["path"])
