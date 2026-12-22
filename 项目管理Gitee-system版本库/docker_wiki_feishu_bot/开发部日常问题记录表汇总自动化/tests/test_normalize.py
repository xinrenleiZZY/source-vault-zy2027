"""源表规整（`当天问题简述=无` → `是否需周汇总=否`）的脱网测试。

守住的几条：
- **只补空白**：`H` 已填「是」或其它值 → 不动，只进 `conflicts`；
- 连续行合并成**一个区间**写（少发请求），不整列重写；
- `RUN_DRY_RUN=true` 时**一字不写**，只落 evidence。
"""

from __future__ import annotations

import datetime as dt
import json
import logging
from pathlib import Path
from typing import Any

import pytest
from config import Settings
from models import DailyRecord
from services.normalize_service import Normalizer, col_letter, row_segments

from services import normalize_service

NONE_TEXT = "无"


@pytest.fixture(autouse=True)
def evidence_in_tmp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """evidence 落到临时目录（`EVIDENCE_DIR` 被按值导入，要打在模块上）。"""
    target = tmp_path / "evidence"
    monkeypatch.setattr(normalize_service, "EVIDENCE_DIR", target)
    return target


class _FakeSheets:
    """替身：只记录 `write_ranges` 的调用。"""

    def __init__(self) -> None:
        self.calls: list[list[tuple[str, list[list[Any]]]]] = []

    def write_ranges(self, ranges: list[tuple[str, list[list[Any]]]]) -> None:
        self.calls.append(list(ranges))


def _record(row_no: int, brief: str, need_weekly: str = "", person: str = "张三") -> DailyRecord:
    """造一条源表记录。"""
    return DailyRecord(
        row_no=row_no,
        raw_day="2026-10-16",
        day=dt.date(2026, 10, 16),
        person=person,
        role="开发",
        module="其他",
        brief=brief,
        need_weekly=need_weekly,
    )


def _normalizer(dry_run: bool = False) -> tuple[Normalizer, _FakeSheets]:
    """造一个走替身表格客户端的 Normalizer。"""
    fake = _FakeSheets()
    settings = Settings(run_dry_run=dry_run)
    return Normalizer(fake, "0QiyKI", settings, logging.getLogger("test")), fake


# ── 工具函数 ──
def test_col_letter() -> None:
    assert col_letter(0) == "A"
    assert col_letter(7) == "H"


def test_row_segments_merges_and_sorts() -> None:
    assert row_segments([9, 3, 4, 5, 10, 4]) == [(3, 5), (9, 10)]


def test_row_segments_single_rows() -> None:
    assert row_segments([7, 20]) == [(7, 7), (20, 20)]


# ── 判定口径 ──
def test_only_blank_weekly_flag_is_filled() -> None:
    normalizer, fake = _normalizer()
    result = normalizer.run(
        [
            _record(2, NONE_TEXT, ""),  # 要补
            _record(7, NONE_TEXT, "否"),  # 已经是「否」→ 跳过
            _record(9, "有内容", ""),  # 简述不是「无」→ 跳过
        ]
    )

    assert result["updated"] == 1
    assert [row["row_no"] for row in result["rows"]] == [2]
    assert result["conflicts"] == []
    assert fake.calls == [[("0QiyKI!H2:H2", [["否"]])]]


def test_filled_yes_is_not_overwritten_but_reported() -> None:
    """保守策略：`H=是` 不动，只进 conflicts（让人自己判断）。"""
    normalizer, fake = _normalizer()
    result = normalizer.run([_record(5, NONE_TEXT, "是"), _record(6, NONE_TEXT, "N")])

    assert result["updated"] == 0
    assert fake.calls == []
    assert [row["row_no"] for row in result["conflicts"]] == [5, 6]


def test_consecutive_rows_become_one_range() -> None:
    normalizer, fake = _normalizer()
    normalizer.run([_record(row, NONE_TEXT, "") for row in (5, 6, 7, 9)])

    ranges = fake.calls[0]
    assert [cell_range for cell_range, _ in ranges] == ["0QiyKI!H5:H7", "0QiyKI!H9:H9"]
    assert ranges[0][1] == [["否"], ["否"], ["否"]]
    assert ranges[1][1] == [["否"]]


def test_nothing_to_do_does_not_write() -> None:
    normalizer, fake = _normalizer()
    result = normalizer.run([_record(2, "有内容", "是"), _record(3, NONE_TEXT, "否")])

    assert result["updated"] == 0
    assert fake.calls == []


# ── 安全阀 ──
def test_dry_run_writes_nothing_but_keeps_evidence(evidence_in_tmp: Path) -> None:
    normalizer, fake = _normalizer(dry_run=True)
    result = normalizer.run([_record(2, NONE_TEXT, ""), _record(3, NONE_TEXT, "")])

    assert result["dry_run"] is True
    assert result["updated"] == 2
    assert fake.calls == []  # 一字不写

    evidence = json.loads(next(evidence_in_tmp.glob("normalize_*.json")).read_text("utf-8"))
    assert evidence["ranges"] == ["0QiyKI!H2:H3"]
    assert [row["row_no"] for row in evidence["result"]["rows"]] == [2, 3]


def test_real_run_writes_once_and_dumps_evidence(evidence_in_tmp: Path) -> None:
    normalizer, fake = _normalizer()
    normalizer.run([_record(4, NONE_TEXT, "")])

    assert len(fake.calls) == 1  # 一次批量提交，不逐格发请求
    assert list(evidence_in_tmp.glob("normalize_*.json"))  # 留档可核对/回滚
