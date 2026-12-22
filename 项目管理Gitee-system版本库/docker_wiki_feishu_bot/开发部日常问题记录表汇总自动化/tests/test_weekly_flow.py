"""weekly：成功/失败都通知 + 瞬时故障重试、数据脏不重试（脱网）。"""

from __future__ import annotations

import datetime as dt
import logging

import pytest
from config import Settings
from exceptions import DirtyModuleError, SheetWriteError
from models import DailyRecord
from services.summary_service import SummaryService

from services import summary_service as summary_module

HEADER = [
    "年份", "月份", "周期", "人员类型", "产品相关", "沟通协作", "流程执行",
    "HS编码", "采购/下单", "设计相关", "资料/文档", "其他", "合计", "问题明细",
]

MONDAY = dt.date(2026, 10, 12)  # 触发日（周一）→ 统计上一周 10/05~10/11
PERIOD_TEXT = "第一周（5-11）"
IN_WINDOW = dt.date(2026, 10, 6)  # 落在取值窗口内的记录日

EXISTING_ROW: list = [
    2026, 10, PERIOD_TEXT, "开发",
    None, None, None, None, None, None, None, None,
    1, "1. 简述",
]
"""汇总表里已有的一行（定位用；位于第 2 行）。"""


@pytest.fixture(autouse=True)
def no_wait(monkeypatch: pytest.MonkeyPatch) -> None:
    """把重试等待改成 0，测试不用真等 5 秒。"""
    monkeypatch.setattr(summary_module, "WEEKLY_RETRY_WAIT", 0)


def record(*, module: str = "其他", person: str = "张三") -> DailyRecord:
    """造一条 H=是 的源表记录。"""
    return DailyRecord(
        row_no=2,
        raw_day="2026-10-06",
        day=IN_WINDOW,
        person=person,
        role="开发",
        module=module,
        brief="简述",
        need_weekly="是",
    )


class FakeSheets:
    """表客户端替身：前 N 次写入失败；读表按范围区分表头/定位。"""

    def __init__(self, *, fail_writes: int = 0) -> None:
        self.reads = 0
        self.writes = 0
        self.written: list[list] | None = None
        self._fail_writes = fail_writes

    def read(self, sheet_id: str, cell_range: str):  # noqa: ANN201
        """返回表头，或「表头 + 一行已有数据」（与线上一致：数据自第 2 行起）。"""
        self.reads += 1
        if cell_range == "A1:AZ1":
            return [HEADER]
        return [HEADER, EXISTING_ROW]

    def write(self, cell_range: str, values: list[list]) -> None:
        """写入（可按次数失败）。"""
        self.writes += 1
        if self.writes <= self._fail_writes:
            raise SheetWriteError("模拟写表失败")
        self.written = values


class FakeRecords:
    """源表读取服务替身。"""

    def __init__(self, items: list[DailyRecord]) -> None:
        self._items = items

    def load(self) -> list[DailyRecord]:
        """返回预设记录。"""
        return list(self._items)


class FakeWeekly:
    """周汇总通知器替身。"""

    def __init__(self) -> None:
        self.done_calls: list[tuple[str, int]] = []
        self.failed_calls: list[tuple[str, str]] = []

    def done(self, period, summaries, total):  # noqa: ANN001, ANN201
        """记录"完成"通知。"""
        self.done_calls.append((period.text(), total))
        return [], True

    def failed(self, period, reason):  # noqa: ANN001, ANN201
        """记录"失败"通知。"""
        self.failed_calls.append((period.text(), reason))


def build(
    *,
    records: list[DailyRecord] | None = None,
    fail_writes: int = 0,
    dry_run: bool = False,
):  # noqa: ANN201
    """组装一个带替身的 SummaryService。"""
    sheets = FakeSheets(fail_writes=fail_writes)
    weekly = FakeWeekly()
    service = SummaryService(
        sheets,
        FakeRecords([record()] if records is None else records),
        Settings(run_dry_run=dry_run),
        logging.getLogger("test"),
        weekly,
    )
    return service, sheets, weekly


def test_not_monday_is_skipped_without_notify() -> None:
    service, _, weekly = build()
    response = service.run(dt.date(2026, 10, 16))  # 周五
    assert response.status.value == "skipped"
    assert (weekly.done_calls, weekly.failed_calls) == ([], [])


def test_no_data_is_skipped_without_notify() -> None:
    service, _, weekly = build(records=[])
    response = service.run(MONDAY)
    assert response.status.value == "skipped"
    assert (weekly.done_calls, weekly.failed_calls) == ([], [])


def test_success_writes_and_notifies_once() -> None:
    service, sheets, weekly = build()
    response = service.run(MONDAY)

    assert response.status.value == "success"
    assert sheets.writes == 1
    assert sheets.written is not None
    assert weekly.done_calls == [(PERIOD_TEXT, 1)]
    assert weekly.failed_calls == []
    assert response.message_sent is True
    assert response.data["notified"] is True
    assert response.data["dry_run"] is False
    assert "values" not in response.data  # 只有排练才回传写表内容


def test_dry_run_skips_write_but_still_notifies() -> None:
    service, sheets, weekly = build(dry_run=True)
    response = service.run(MONDAY)

    assert sheets.writes == 0
    assert weekly.done_calls == [(PERIOD_TEXT, 1)]
    assert response.data["dry_run"] is True
    assert response.data["values"]  # 排练时回传写表内容，便于核对


def test_transient_write_failure_is_retried_once() -> None:
    service, sheets, weekly = build(fail_writes=1)
    response = service.run(MONDAY)

    assert sheets.writes == 2  # 首次失败 + 重试成功
    assert response.status.value == "success"
    assert weekly.done_calls == [(PERIOD_TEXT, 1)]
    assert weekly.failed_calls == []


def test_write_failure_exhausts_retries_then_notifies_and_raises() -> None:
    service, sheets, weekly = build(fail_writes=99)
    with pytest.raises(SheetWriteError):
        service.run(MONDAY)

    assert sheets.writes == 2  # config.WEEKLY_RETRY_ATTEMPTS
    assert weekly.done_calls == []
    assert len(weekly.failed_calls) == 1
    assert "模拟写表失败" in weekly.failed_calls[0][1]


def test_dirty_data_is_not_retried_but_still_notifies() -> None:
    """数据脏（表头外模块值）→ 重试无意义，只尝试一次。"""
    service, sheets, weekly = build(records=[record(module="检查ai")])
    with pytest.raises(DirtyModuleError):
        service.run(MONDAY)

    assert sheets.reads == 1  # 只读了一次表头就中断（没有第二次尝试）
    assert sheets.writes == 0
    assert len(weekly.failed_calls) == 1
    assert "检查ai" in weekly.failed_calls[0][1]
